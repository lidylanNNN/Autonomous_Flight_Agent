'''用显式模型和环境替身检查整轮确认、循环上限及失败停止。'''
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from agent.components.behavior_parser import extract_decision
from agent.workflows.human_session import run_session


@pytest.mark.parametrize(('test_input_case', 'expected_output_calls', 'expected_output_status'), [
    ('finish', 0, 'MODEL_FINISHED'), ('fail', 0, 'MODEL_FAILED'),
    ('wait', 0, 'USER_CANCELLED'), ('reject', 0, 'USER_REJECTED'),
    ('eof', 0, 'SESSION_STOPPED'), ('loop', 12, 'DECISION_LIMIT_REACHED'),
    ('tool_failure', 1, 'GOAL_FAILED'), ('invalid_report', 1, 'GOAL_FAILED'),
    ('step_error', 1, 'GOAL_FAILED'), ('observation_failure', 0, 'GOAL_FAILED'),
    ('decision_error', 0, 'GOAL_FAILED'), ('model_failed', 0, 'GOAL_FAILED'),
    ('trace_error', 0, 'trace_error'),
    ('two_rounds', 2, 'MODEL_FINISHED'),
])
def test_temp_goal_control(test_input_case: str, expected_output_calls: int,
                           expected_output_status: str) -> None:
    '''每个列表分别确认；第二次决策保留真实结果，失败和拒绝后不再请求模型。'''
    test_temp_env, test_temp_agent, test_temp_logger = Mock(), Mock(), Mock()
    obs = SimpleNamespace(success=True)
    test_temp_env.get_obs.return_value = obs
    test_input_report = {'success': test_input_case != 'tool_failure',
                         'steps': [{'name': 'resolve_poi', 'output': 'test_temp_raw'}]}
    test_temp_env.step.return_value = (obs, 0, False, {
        'execution_result': None if test_input_case == 'invalid_report' else test_input_report})
    if test_input_case == 'step_error':
        test_temp_env.step.side_effect = RuntimeError('test_temp_timeout')
    test_temp_events, test_temp_contexts = [], []
    test_temp_answered = False

    def test_temp_record(event: dict) -> None:
        '''复制实际控制事件，或在确认记录写入时注入故障。'''
        if test_input_case == 'trace_error' and event['status'] == 'USER_CONFIRMED':
            raise OSError('test_temp_record_failed')
        test_temp_events.append(json.loads(json.dumps(event)))

    def test_temp_decide(human: str, observation: object, goal_history: list) -> SimpleNamespace:
        '''固定控制结果；不模拟真实模型推理。'''
        assert human == 'test_temp_goal'
        test_temp_contexts.append(json.loads(json.dumps(goal_history)))
        if test_input_case == 'decision_error':
            raise RuntimeError('test_temp_unavailable')
        if test_input_case == 'model_failed':
            return SimpleNamespace(success=False, info='LLM_BUDGET_EXCEEDED')
        control = {'finish': 'FINISH', 'fail': 'FAIL', 'wait': 'WAIT_USER'}.get(test_input_case, 'CONTINUE')
        if test_input_case == 'two_rounds' and len(test_temp_contexts) == 3:
            control = 'FINISH'
        decision = {'schema_version': 1, 'control': control, 'message': 'test_temp_reason',
                    'actions': [{'name': 'resolve_poi', 'input': '{"query":"test_temp_name"}'}]
                    if control == 'CONTINUE' else []}
        return SimpleNamespace(success=True, response='```json\n'+json.dumps(decision)+'\n```')

    def test_temp_read_input(prompt: str) -> str:
        '''新目标只给一次；确认后更改观察可验证执行前复查。'''
        nonlocal test_temp_answered
        if prompt == '目标> ':
            if test_temp_answered:
                raise EOFError
            test_temp_answered = True
            return 'test_temp_goal'
        if prompt.startswith('回答 '):
            return '取消 '+prompt.split()[1]
        assert test_temp_env.step.call_count == sum(e['status'] == 'EXECUTION_RETURNED' for e in test_temp_events)
        if test_input_case == 'eof':
            raise EOFError
        if test_input_case == 'observation_failure':
            test_temp_env.get_obs.return_value = SimpleNamespace(success=False)
        task_id = test_temp_events[-1]['task_id']
        return f'{"拒绝" if test_input_case == "reject" else "确认"} {task_id}'

    test_temp_agent.get_action.side_effect = test_temp_decide
    test_temp_agent.extract_decision.side_effect = lambda result: extract_decision(result.response)
    if test_input_case == 'trace_error':
        with pytest.raises(OSError, match='test_temp_record_failed'):
            run_session(test_temp_env, test_temp_agent, test_temp_read_input,
                        is_running=lambda: True, logger=test_temp_logger, record=test_temp_record)
    else:
        run_session(test_temp_env, test_temp_agent, test_temp_read_input,
                    is_running=lambda: True, logger=test_temp_logger, record=test_temp_record)
        assert test_temp_events[-1]['status'] == expected_output_status
        assert test_temp_events[-1]['goal_outcome'] == ('MODEL_COMPLETED' if expected_output_status == 'MODEL_FINISHED' else 'ABORTED')
    assert test_temp_env.step.call_count == expected_output_calls
    assert test_temp_contexts[0] == []
    for index, history in enumerate(test_temp_contexts[1:], 1):
        reports = [entry['content'] for entry in history if entry['kind'] == 'execution_result']
        assert reports == [test_input_report] * index
    if test_input_case == 'two_rounds':
        assert len(test_temp_contexts) == 3
        assert len({e['task_id'] for e in test_temp_events if e['status'] == 'USER_CONFIRMED'}) == 2


@pytest.mark.parametrize('test_input_limit', [0, 13, True])
def test_temp_reject_invalid_limit(test_input_limit: int) -> None:
    '''非法次数上限在观察、模型请求及任何动作之前被拒绝。'''
    test_temp_env, test_temp_agent = Mock(), Mock()
    with pytest.raises(ValueError, match='INVALID_MAX_DECISIONS'):
        run_session(test_temp_env, test_temp_agent, Mock(), is_running=lambda: True,
                    logger=Mock(), record=Mock(), max_decisions=test_input_limit)
    test_temp_env.get_obs.assert_not_called()
    test_temp_agent.get_action.assert_not_called()
