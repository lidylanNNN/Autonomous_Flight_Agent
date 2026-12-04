'''只验证提问/回答接线与等待边界，模型和环境为明确替身。'''
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from agent.components.behavior_parser import extract_decision
from agent.workflows.human_session import run_session


@pytest.mark.parametrize(('test_input_case', 'expected_output_status', 'expected_output_request_cnt'), [
    ('answer', 'MODEL_FINISHED', 2), ('after_execution', 'MODEL_FINISHED', 3),
    ('repeat', 'DECISION_LIMIT_REACHED', 4), ('cancel', 'USER_CANCELLED', 1),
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

    def test_temp_decide(human: str, observation: object, previous_turn: dict | None,
                         clarifications: list) -> SimpleNamespace:
        '''仅脚本化模型控制，记录真正传入的原目标、历史和问答。'''
        assert human == 'test_temp_original_goal'
        test_temp_requests.append(json.loads(json.dumps({'previous': previous_turn, 'qa': clarifications})))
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
    assert test_temp_requests[0]['qa'] == []
    answers = [e for e in test_temp_events if e['status'] == 'ANSWER_RECEIVED']
    assert all(e['answer'] == test_input_answer for e in answers)
    for request in test_temp_requests:
        assert len({qa['question_id'] for qa in request['qa']}) == len(request['qa'])
    if test_input_case == 'after_execution':
        assert test_temp_requests[-1]['previous']['execution_result'] == test_input_report
        assert test_temp_requests[-1]['qa'][0]['answer'] == test_input_answer
    if test_input_case == 'repeat':
        assert [len(request['qa']) for request in test_temp_requests] == [0, 1, 2, 3]
