'''执行前完整校验 JSON Lines 行为，任何非法项均不得派发。'''
import json

MAX_ACTIONS = 16


def parse_sequence(behavior: str, action_names: frozenset[str]) -> list[tuple[str, str]]:
    '''校验名称、字段、输入类型和动作上限，保留原顺序。'''
    actions: list[tuple[str, str]] = []
    for line_number, raw_line in enumerate(behavior.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            action = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f'INVALID_BEHAVIOR line={line_number}: {error.msg}') from error
        if not isinstance(action, dict) or set(action) != {'name', 'input'}:
            raise ValueError(f'INVALID_BEHAVIOR line={line_number}: expected name and input')
        name, action_input = action['name'], action['input']
        if not isinstance(name, str) or name not in action_names:
            raise ValueError(f'INVALID_ACTION line={line_number}: {name!r}')
        if not isinstance(action_input, str):
            raise ValueError(f'INVALID_INPUT line={line_number}: expected text')  # noqa: TRY004 -- 保留服务的统一解析失败语义
        actions.append((name, action_input))
        if len(actions) > MAX_ACTIONS:
            raise ValueError(f'INVALID_BEHAVIOR: more than {MAX_ACTIONS} actions')
    if not actions:
        raise ValueError('INVALID_BEHAVIOR: empty sequence')
    return actions
