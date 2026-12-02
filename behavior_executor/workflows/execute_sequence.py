'''有限序列执行：完整预校验，传递前项输出，首项失败即停。'''
import json
from collections.abc import Callable

from behavior_executor.components.sequence_parser import parse_sequence
from behavior_executor.contracts.action_result import (
    ActionCallFailed,
    ActionResult,
    ActionUnavailable,
    BehaviorResult,
)


def execute_sequence(
    behavior: str,
    action_names: frozenset[str],
    invoke: Callable[[str, str, str], ActionResult | None],
) -> BehaviorResult:
    '''调用注入的动作接口，保留原始输出及截至失败的全部步骤。'''
    steps: list[dict[str, object]] = []

    def finish(success: bool, summary: str, info: int) -> BehaviorResult:
        '''生成与现有服务相同的结果信封。'''
        return BehaviorResult(success, json.dumps(
            {'schema_version': 1, 'summary': summary, 'steps': steps}, ensure_ascii=False,
        ), info)

    try:
        actions = parse_sequence(behavior, action_names)
    except ValueError as error:
        return finish(False, str(error), -1)

    prev_output = ''
    for index, (name, action_input) in enumerate(actions, start=1):
        step: dict[str, object] = {
            'index': index, 'name': name, 'success': None, 'output': None, 'error': None,
        }
        steps.append(step)
        try:
            result = invoke(name, action_input, prev_output)
        except ActionUnavailable:
            summary = f'ATOMIC_ACTION_UNAVAILABLE name={name}'
            step['error'] = summary
            return finish(False, summary, -2)
        except ActionCallFailed as error:
            summary = f'ATOMIC_ACTION_CALL_FAILED name={name}: {error}'
            step['error'] = summary
            return finish(False, summary, -6)
        if result is None:
            summary = f'ATOMIC_ACTION_TIMEOUT name={name}'
            step['error'] = summary
            return finish(False, summary, -6)
        step['success'], step['output'] = result.success, result.output
        if not result.success:
            return finish(False, f'ATOMIC_ACTION_FAILED name={name}: {result.output}', 0)
        prev_output = result.output
    return finish(True, 'successfully executed behavior', 0)
