'''提取完整 JSON Lines 行为，保持现有围栏约束。'''
import re

_BEHAVIOR_BLOCK = re.compile(r'\s*```json\s*\n(?P<behavior>.*?)\n```\s*', re.DOTALL)

def extract_behavior(response: str) -> str:
    '''提取模型返回的非空 JSON 代码块。'''
    match = _BEHAVIOR_BLOCK.fullmatch(response)
    if match is None or not match.group('behavior').strip():
        raise ValueError('INVALID_BEHAVIOR_RESPONSE: expected one nonempty json code block')
    return match.group('behavior').strip()
