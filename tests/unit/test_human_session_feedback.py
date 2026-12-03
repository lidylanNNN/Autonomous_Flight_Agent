'''用明确的 Agent/环境替身验证轮间失败状态，不模拟真实模型或飞机。'''
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from agent.workflows.human_session import run_session


@pytest.mark.parametrize(('test_input_fault', 'expected_output_error'), [
    ('decision_error', 'DECISION_UNAVAILABLE'),
    ('decision_failed', 'DECISION_FAILED'),
    ('invalid_behavior', 'INVALID_BEHAVIOR_RESPONSE'),
    ('step_error', 'EXECUTION_STATE_UNKNOWN'),
    ('invalid_result', 'INVALID_BEHAVIOR_RESULT'),
])
def test_temp_failed_turn_replaces_old_success(test_input_fault: str,
                                              expected_output_error: str) -> None:
    '''空输入不触发规划；新失败不能携带旧成功报告冒充当前轮结果。'''
    test_temp_contexts = []
    test_input_report = {'success': True, 'steps': [{'name': 'resolve_poi', 'output': 'test_temp_raw'}]}
    test_temp_env, test_temp_agent = Mock(), Mock()
    test_temp_env.get_obs.return_value = 'test_temp_observation'
    test_temp_env.step.side_effect = [
        ('test_temp_observation', 0, False, {'execution_result': test_input_report}),
        RuntimeError('test_temp_timeout') if test_input_fault == 'step_error'
        else ('test_temp_observation', 0, False, {'execution_result': None}),
    ]

    def test_temp_decide(human: str, observation: str, previous_turn: dict | None) -> SimpleNamespace:
        '''记录生产主循环交出的上下文，并在指定阶段注入第二轮失败。'''
        test_temp_contexts.append(previous_turn)
        if human == 'second' and test_input_fault == 'decision_error':
            raise RuntimeError('test_temp_unavailable')
        success = human != 'third' and not (human == 'second' and test_input_fault == 'decision_failed')
        return SimpleNamespace(success=success, info='test_temp_model', response=human)

    def test_temp_extract(result: SimpleNamespace) -> str:
        '''只替换行为提取边界，不创建可被误认为真实动作的执行结果。'''
        if result.response == 'second' and test_input_fault == 'invalid_behavior':
            raise ValueError('test_temp_invalid')
        return 'test_temp_behavior'

    test_temp_agent.get_action.side_effect = test_temp_decide
    test_temp_agent.extract_behavior.side_effect = test_temp_extract
    test_temp_inputs = iter(['first', ' ', 'second', 'third'])

    def test_temp_read_input(prompt: str) -> str:
        '''提供三轮输入和一个空行，结束后以 EOF 停止。'''
        try:
            return next(test_temp_inputs)
        except StopIteration:
            raise EOFError from None

    run_session(test_temp_env, test_temp_agent, test_temp_read_input,
                is_running=lambda: True, logger=Mock())
    assert len(test_temp_contexts) == 3 and test_temp_contexts[0] is None
    assert test_temp_contexts[1]['execution_result'] == test_input_report
    assert test_temp_contexts[2]['error_code'] == expected_output_error
    assert test_temp_contexts[2]['execution_result'] is None
    assert 'test_temp_raw' not in json.dumps(test_temp_contexts[2])
