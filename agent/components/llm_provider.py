'''一次模型 HTTP 请求及响应核对，不创建 ROS 对象。'''
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request
from typing import Any

from agent.components.llm_budget import reserve_budget, usage_cost

_HTTP_TIMEOUT_S = 30.0


_MAX_RESPONSE_BYTES = 256 * 1024


class _LLMError(Exception):
    '''仅携带可公开的稳定错误码。'''


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    '''禁止认证请求随 HTTP 重定向转发。'''

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        '''返回 None，使标准库将重定向作为 HTTP 错误处理。'''
        return


def _request_completion(prompt: str, info: dict[str, Any], *, image_png: bytes | None = None) -> str:
    '''发送一次非思考请求；保存用量，拒绝不完整结果，不重试。'''
    key = os.environ.get('FLIGHT_LLM_API_KEY', '')
    base = os.environ.get('FLIGHT_LLM_BASE_URL', 'https://api.deepseek.com').rstrip('/')
    model = os.environ.get('FLIGHT_LLM_MODEL', 'deepseek-flash')
    if not key.strip() or base not in (
        'https://api.deepseek.com', 'https://api.deepseek.com/v1',
    ) or model != 'deepseek-flash':
        raise _LLMError('LLM_CONFIG_ERROR')
    content: str | list[dict[str, Any]] = prompt
    if image_png is not None:
        if not image_png.startswith(b'\x89PNG\r\n\x1a\n') or len(image_png) > 8 * 1024 * 1024:
            raise _LLMError('LLM_INVALID_IMAGE')
        content = [
            {'type': 'text', 'text': prompt},
            {'type': 'image_url', 'image_url': {
                'url': 'data:image/png;base64,' + base64.b64encode(image_png).decode('ascii'),
            }},
        ]
    request = urllib.request.Request(
        base + '/chat/completions',
        data=json.dumps({
            'model': model, 'messages': [{'role': 'user', 'content': content}],
            'thinking': {'type': 'disabled'}, 'max_tokens': 512,
            'stream': False, 'temperature': 0,
        }, ensure_ascii=False).encode('utf-8'),
        headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'},
        method='POST',
    )
    with reserve_budget(prompt, info):
        with urllib.request.build_opener(_NoRedirect()).open(
            request, timeout=_HTTP_TIMEOUT_S,
        ) as response:
            if response.status != 200:
                info['http_status'] = response.status
                raise _LLMError('LLM_HTTP_ERROR')
            raw = response.read(_MAX_RESPONSE_BYTES + 1)
        if len(raw) > _MAX_RESPONSE_BYTES:
            raise _LLMError('LLM_INVALID_RESPONSE')
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise _LLMError('LLM_INVALID_RESPONSE')
        info.update({
            'model': data.get('model'), 'response_id': data.get('id'),
            'usage': data.get('usage'),
        })
        usage = data.get('usage')
        if usage_cost(usage) is None:
            raise _LLMError('LLM_USAGE_UNAVAILABLE')
        choices = data.get('choices')
        if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
            raise _LLMError('LLM_INVALID_RESPONSE')
        choice = choices[0]
        info['finish_reason'] = choice.get('finish_reason')
        if info['finish_reason'] != 'stop':
            raise _LLMError('LLM_TRUNCATED' if info['finish_reason'] == 'length' else 'LLM_INCOMPLETE')
        message = choice.get('message')
        if not isinstance(message, dict) or message.get('role') != 'assistant' or (
            message.get('tool_calls') or not isinstance(message.get('content'), str)
            or not message['content'].strip()
        ) or not isinstance(data.get('model'), str) or not data['model']:
            raise _LLMError('LLM_INVALID_RESPONSE')
        return str(message['content'])
