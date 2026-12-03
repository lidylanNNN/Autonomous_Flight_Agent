'''通过环境配置调用 DeepSeek；保留显式固定行为开发模式。'''

from __future__ import annotations

import json
import urllib.error
import urllib.request
from http.client import HTTPException
from typing import Any

from rclpy.node import Node
from rosllm_srvs.srv import LLM

from agent.components.llm_budget import BudgetError
from agent.components.llm_provider import _LLMError, _request_completion

_FIXED_BEHAVIOR = '```json\n' + json.dumps({
    'schema_version': 1, 'control': 'CONTINUE',
    'actions': [{'name': 'hold', 'input': '{"duration_s":1.0}'}, {'name': 'rtl', 'input': '{}'}],
    'message': '显式固定开发回复：保持后返航；当前查询主入口会拒绝这些动作。',
}, ensure_ascii=False) + '\n```'


class LLMNode(Node):
    '''持有串行 LLM 服务，模型只生成文本，不执行动作。'''

    def __init__(self) -> None:
        super().__init__('llm_node')
        self.declare_parameter('mx_fixed_behavior', False)
        self.create_service(LLM, 'call_llm', self.get_response)

    def get_response(self, request: LLM.Request, response: LLM.Response) -> LLM.Response:
        '''返回固定开发行为或一次真实模型结果；失败清空行为且不回显异常。'''
        if self.get_parameter('mx_fixed_behavior').value is True:
            response.success = True
            response.response = _FIXED_BEHAVIOR
            response.info = 'MX_FIXED_BEHAVIOR: hold,rtl'
            return response
        info: dict[str, Any] = {'source': 'deepseek_api', 'error_code': None}
        response.success = False
        response.response = ''
        try:
            response.response = _request_completion(request.prompt, info)
            response.success = True
        except (_LLMError, BudgetError) as error:
            info['error_code'] = str(error)
        except urllib.error.HTTPError as error:
            info.update(error_code='LLM_HTTP_ERROR', http_status=error.code)
            error.close()
        except (TimeoutError, urllib.error.URLError) as error:
            timed_out = isinstance(error, TimeoutError) or isinstance(
                getattr(error, 'reason', None), TimeoutError,
            )
            info['error_code'] = 'LLM_TIMEOUT' if timed_out else 'LLM_NETWORK_ERROR'
        except (ValueError, TypeError, HTTPException):
            info['error_code'] = 'LLM_INVALID_RESPONSE'
        except OSError:
            info['error_code'] = 'LLM_NETWORK_ERROR'
        response.info = json.dumps(info, ensure_ascii=False, sort_keys=True)
        return response
