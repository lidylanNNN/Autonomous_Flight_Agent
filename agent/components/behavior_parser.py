'''检查统一模型回复；只有 CONTINUE 的动作列表可交给执行器。'''
import json
import re
from dataclasses import dataclass
from typing import Any

from behavior_executor.components.registry import ATOMIC_ACTION_REGISTRY

# 仅开放共享 Registry 已定义的工具；飞行动作仍经过原有 Gate。
ENABLED_ACTIONS = frozenset(ATOMIC_ACTION_REGISTRY)

_BEHAVIOR_BLOCK = re.compile(r'\s*```json\s*\n(?P<behavior>.*?)\n```\s*', re.DOTALL)


@dataclass(frozen=True)
class AgentDecision:
    '''保存检查后的控制指令、原顺序动作和说明。'''
    control: str
    actions: list[dict[str, str]]
    message: str

    def described_tool_names(self) -> list[str]:
        '''读取已验证的工具查询名单。'''
        return json.loads(self.actions[0]['input'])['names']

    def behavior(self) -> str:
        '''仅把待执行列表编码为 JSON Lines，保留 input 字符串。'''
        if self.control != 'CONTINUE':
            raise ValueError('INVALID_BEHAVIOR_RESPONSE: control has no actions')
        return '\n'.join(json.dumps(action, ensure_ascii=False) for action in self.actions)


def extract_decision(response: str) -> AgentDecision:
    '''拒绝旧格式、重复字段及非法控制，不修复或猜测模型原文。'''
    match = _BEHAVIOR_BLOCK.fullmatch(response)
    if match is None:
        raise ValueError('INVALID_BEHAVIOR_RESPONSE: expected one json block')
    try:
        value = json.loads(match.group('behavior'), object_pairs_hook=_unique_object,
                           parse_constant=_reject_constant)
        if not isinstance(value, dict) or set(value) != {'schema_version', 'control', 'actions', 'message'}:
            raise ValueError('expected schema_version, control, actions, message')
        if type(value['schema_version']) is not int or value['schema_version'] != 1:
            raise ValueError('unsupported schema_version')
        control, actions, message = value['control'], value['actions'], value['message']
        if not isinstance(control, str) or control not in {'CONTINUE', 'DESCRIBE_TOOLS', 'WAIT_USER', 'FINISH', 'FAIL'}:
            raise ValueError('unsupported control')
        if not isinstance(message, str) or not message.strip() or not isinstance(actions, list):
            raise ValueError('expected message and actions')
        if (control == 'CONTINUE' and not 1 <= len(actions) <= 16
                or control == 'DESCRIBE_TOOLS' and len(actions) != 1
                or control not in {'CONTINUE', 'DESCRIBE_TOOLS'} and actions):
            raise ValueError('actions do not match control')
        for action in actions:
            if (not isinstance(action, dict) or set(action) != {'name', 'input'}
                    or not isinstance(action['name'], str) or not action['name']
                    or not isinstance(action['input'], str)):
                raise ValueError('expected action name and input strings')
            if not isinstance(json.loads(action['input'], object_pairs_hook=_unique_object,
                                         parse_constant=_reject_constant), dict):
                raise ValueError('input must encode an object')  # noqa: TRY004 -- 统一模型格式错误
        decision = AgentDecision(control, actions, message)
        if control == 'DESCRIBE_TOOLS':
            arguments = json.loads(actions[0]['input'])
            names = arguments.get('names')
            if (actions[0]['name'] != 'describe_tools' or set(arguments) != {'names'}
                    or not isinstance(names, list) or not 1 <= len(names) <= len(ENABLED_ACTIONS)
                    or any(not isinstance(name, str) or name not in ENABLED_ACTIONS for name in names)
                    or len(set(names)) != len(names)):
                raise ValueError('describe_tools expects distinct enabled tool names')
        return decision
    except (ValueError, RecursionError) as error:
        raise ValueError(f'INVALID_BEHAVIOR_RESPONSE: {error}') from error


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    '''拒绝 JSON 对象中重复的字段，避免展示和执行有不同解释。'''
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate field: {key}')
        result[key] = value
    return result


def _reject_constant(value: str) -> Any:
    '''拒绝 JSON 标准以外的 NaN 和 Infinity。'''
    raise ValueError(f'invalid number: {value}')


def extract_behavior(response: str) -> str:
    '''从新格式 CONTINUE 提取动作列表；不兼容旧模型回复。'''
    return extract_decision(response).behavior()
