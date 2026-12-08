'''只验证提问/回答接线与等待边界，模型和环境为明确替身。'''
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from agent.components.behavior_parser import extract_decision
from agent.workflows.human_session import run_session


@pytest.mark.parametrize(('test_input_case', 'expected_output_status', 'expected_output_request_cnt'), [
    ('answer', 'MODEL_FINISHED', 2), ('after_execution', 'MODEL_FINISHED', 3),
    ('repeat', 'DECISION_LIMIT_REACHED', 12), ('cancel', 'USER_CANCELLED', 1),
    ('eof', 'SESSION_STOPPED', 1), ('bad_observation', 'GOAL_FAILED', 1),
    ('answer_trace_failure', 'trace_failure', 1),
])
def test_temp_question_answers_stay_with_goal(test_input_case: str, expected_output_status: str,
                                              expected_output_request_cnt: int) -> None:
    '''有效回答原样传递，旧编号和空回答不恢复；保留已有结果且不重放任务。'''
    test_temp_env, test_temp_agent = Mock(), Mock()
    obs = SimpleNamespace(success=True)
    test_temp_env.get_obs.return_value = obs
    test_input_report = {'success': True, 'steps': [{'name': 'resolve_poi', 'output': 'test_temp_raw'}]}
    test_temp_env.step.return_value = (obs, 0, False, {'execution_result': test_input_report})
    test_temp_events, test_temp_requests, test_temp_questions = [], [], []
    test_temp_attempts: dict[str, int] = {}
    test_temp_goal_sent = False
    test_input_answer = '  University Hall (UNIV) "原文"  '

    def test_temp_record(event: dict) -> None:
        '''复制控制记录，必要时注入答案写盘失败。'''
        if test_input_case == 'answer_trace_failure' and event['status'] == 'ANSWER_RECEIVED':
            raise OSError('test_temp_answer_trace_failed')
        test_temp_events.append(json.loads(json.dumps(event)))

    def test_temp_decide(human: str, observation: object, goal_history: list) -> SimpleNamespace:
        '''仅脚本化模型控制，记录真正传入的原目标、历史和问答。'''
        assert human == 'test_temp_original_goal'
        test_temp_requests.append(json.loads(json.dumps(goal_history)))
        index = len(test_temp_requests)
        control = 'WAIT_USER' if index == 1 or test_input_case == 'repeat' else 'FINISH'
        if test_input_case == 'after_execution':
            control = {1: 'CONTINUE', 2: 'WAIT_USER', 3: 'FINISH'}[index]
        value = {'schema_version': 1, 'control': control, 'message': f'test_temp_model_question_{index}',
                 'actions': [{'name': 'resolve_poi', 'input': '{"query":"test_temp_name"}'}]
                 if control == 'CONTINUE' else []}
        return SimpleNamespace(success=True, response='```json\n'+json.dumps(value)+'\n```')

    def test_temp_read_input(prompt: str) -> str:
        '''每个问题先提交空值、旧编号、空答案，均不能触发额外请求。'''
        nonlocal test_temp_goal_sent
        if prompt == '目标> ':
            if test_temp_goal_sent:
                raise EOFError
            test_temp_goal_sent = True
            return 'test_temp_original_goal'
        if prompt.startswith('确认 '):
            return '确认 '+prompt.split()[1]
        question_id = prompt.split()[1]
        assert test_temp_events[-1]['status'] == 'WAITING_FOR_ANSWER'
        assert len(test_temp_requests) == test_temp_events[-1]['decision_cnt']
        test_temp_attempts[question_id] = test_temp_attempts.get(question_id, 0)+1
        attempt = test_temp_attempts[question_id]
        if attempt == 1: return ' '
        if attempt == 2: return '回答 '+(test_temp_questions[-1] if test_temp_questions else 'test_temp_old_id')+' 旧回答'
        if attempt == 3: return f'回答 {question_id}   '
        test_temp_questions.append(question_id)
        if test_input_case == 'cancel': return f'取消 {question_id}'
        if test_input_case == 'eof': raise EOFError
        if test_input_case == 'bad_observation':
            test_temp_env.get_obs.return_value = SimpleNamespace(success=False)
        return f'回答 {question_id} '+test_input_answer

    test_temp_agent.get_action.side_effect = test_temp_decide
    test_temp_agent.extract_decision.side_effect = lambda result: extract_decision(result.response)
    if test_input_case == 'answer_trace_failure':
        with pytest.raises(OSError, match='test_temp_answer_trace_failed'):
            run_session(test_temp_env, test_temp_agent, test_temp_read_input, is_running=lambda: True,
                        logger=Mock(), record=test_temp_record)
    else:
        run_session(test_temp_env, test_temp_agent, test_temp_read_input, is_running=lambda: True,
                    logger=Mock(), record=test_temp_record)
        assert test_temp_events[-1]['status'] == expected_output_status
    assert len(test_temp_requests) == expected_output_request_cnt
    assert test_temp_env.step.call_count == int(test_input_case == 'after_execution')
    assert test_temp_requests[0] == []
    answers = [e for e in test_temp_events if e['status'] == 'ANSWER_RECEIVED']
    assert all(e['answer'] == test_input_answer for e in answers)
    for request in test_temp_requests:
        answers = [entry for entry in request if entry['kind'] == 'answer']
        assert len({qa['question_id'] for qa in answers}) == len(answers)
        assert all(qa['content'] == test_input_answer for qa in answers)
    if test_input_case == 'after_execution':
        assert [e['content'] for e in test_temp_requests[-1] if e['kind'] == 'execution_result'] == [test_input_report]
        assert [e['content'] for e in test_temp_requests[-1] if e['kind'] == 'answer'] == [test_input_answer]
    if test_input_case == 'repeat':
        assert [sum(e['kind'] == 'answer' for e in request) for request in test_temp_requests] == list(range(expected_output_request_cnt))


def test_temp_describe_tools_loads_only_requested_parameters_before_confirmation() -> None:
    '''目录查询与动作确认分开，后续模型只收到查询过的参数。'''
    from agent.components.prompt_builder import build_prompt

    test_temp_env, test_temp_agent = Mock(), Mock()
    obs = SimpleNamespace(success=True)
    test_temp_env.get_obs.return_value = obs
    test_temp_env.step.return_value = (obs, 0, False, {'execution_result': {'success': True}})
    test_temp_agent.extract_decision.side_effect = lambda result: extract_decision(result.response)
    test_input_replies = iter([
        ('DESCRIBE_TOOLS', [{'name': 'describe_tools', 'input': '{"names":["goto","capture_photo"]}'}]),
        ('CONTINUE', [{'name': 'capture_photo', 'input': '{}'}]),
        ('FINISH', []),
    ])
    test_temp_prompts = []
    test_temp_events = []

    def test_temp_get_action(human, obs, *, goal_history):
        test_temp_prompts.append(build_prompt(human, 'observation', 'source', 'short directory', goal_history))
        control, actions = next(test_input_replies)
        return SimpleNamespace(success=True, response='\x60\x60\x60json\n' + json.dumps({
            'schema_version': 1, 'control': control, 'actions': actions, 'message': 'test',
        }) + '\n\x60\x60\x60')

    def test_temp_read_input(prompt):
        if not test_temp_events:
            return 'test goal'
        if prompt.startswith('确认 '):
            test_temp_env.step.assert_not_called()
            return '确认 ' + prompt.split()[1]
        raise EOFError

    test_temp_agent.get_action.side_effect = test_temp_get_action
    run_session(test_temp_env, test_temp_agent, test_temp_read_input, is_running=lambda: True,
                logger=Mock(), record=test_temp_events.append)
    assert 'input_schema=' not in test_temp_prompts[0]
    assert 'RequestedToolDetails:' in test_temp_prompts[1]
    assert 'latitude_deg' in test_temp_prompts[1] and 'capture_photo output fields:' in test_temp_prompts[1]
    assert 'inspect_image output fields:' not in test_temp_prompts[1]
    assert test_temp_prompts[2].count('RequestedToolDetails:') == 1
    test_temp_env.step.assert_called_once_with('{"name": "capture_photo", "input": "{}"}')
    assert [event['status'] for event in test_temp_events].count('AWAITING_CONFIRMATION') == 1
