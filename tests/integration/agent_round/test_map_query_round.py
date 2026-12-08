'''正式入口经真实执行器调用独立地图；模型及观察是明确替身，不运行飞机。'''
import json
import os
import signal
import subprocess
from pathlib import Path
from threading import Event, Thread

import pytest
import rclpy
from ament_index_python.packages import get_package_prefix
from rclpy.executors import MultiThreadedExecutor
from rosllm_srvs.srv import LLM, Observation

from agent.entrypoints.ros_agent_srv import main
from behavior_executor.adapters.ros2.sequence_executor_node import SequenceExecutor
from behavior_executor.components.registry import get_atomic_action_spec
from behavior_executor.contracts.action_result import ActionResult


@pytest.mark.parametrize(('test_input_query', 'test_input_catalog', 'expected_output_status',
                          'test_input_round_cnt', 'test_input_answer', 'test_input_clarify'), [
    ('test_temp_unconfigured', None, 'NOT_FOUND', 1, 'confirm', False),
    ('University Hall (UNIV)', 'map/config/purdue_places.json', 'UNIQUE', 1, 'confirm', False),
    ('test_temp_unknown', 'map/config/purdue_places.json', 'NOT_FOUND', 1, 'confirm', False),
    ('University Hall (UNIV)', 'map/config/purdue_places.json', 'UNIQUE', 2, 'confirm', False),
    ('University Hall (UNIV)', 'map/config/purdue_places.json', 'UNIQUE', 2, 'reject_second', False),
    ('University Hall (UNIV)', 'map/config/purdue_places.json', 'UNIQUE', 1, 'confirm', True),
    ('test_temp_unknown', 'map/config/purdue_places.json', 'NOT_FOUND', 1, 'confirm', True),
])
def test_temp_catalog_through_agent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                     test_input_query: str, test_input_catalog: str | None,
                                     expected_output_status: str, test_input_round_cnt: int,
                                     test_input_answer: str, test_input_clarify: bool) -> None:
    '''每轮两项查询只确认一次，第二轮仍须确认；真实报告进入自动请求，未找到后交回模型提问，故障不续跑。'''
    rclpy.init(args=['--ros-args', '-p', f'behavior_result_dir:={tmp_path / "behavior_results"}'])
    sequence = SequenceExecutor(action_timeout_s=2.0)
    test_temp_services = rclpy.create_node('test_temp_map_context')
    test_temp_prompts, test_temp_calls, test_temp_confirmations = [], [], []
    test_input_human = ('请查询那个地方的位置，不飞行。' if test_input_clarify
                        else f'查询 {test_input_query} 的地点信息，不飞行。')
    test_input_actions = [{'name': 'resolve_poi', 'input': json.dumps({'query': test_input_query})}] * 2
    test_temp_invoke = sequence.invoke

    def test_temp_record_invoke(name: str, action_input: str, prev_output: str) -> ActionResult | None:
        '''保留真实服务调用，仅记录执行器实际发出的参数和前项结果。'''
        test_temp_calls.append((name, action_input, prev_output))
        return test_temp_invoke(name, action_input, prev_output)

    monkeypatch.setattr(sequence, 'invoke', test_temp_record_invoke)

    def test_temp_observation(request: Observation.Request,
                              response: Observation.Response) -> Observation.Response:
        '''返回有明确来源的观察替身，不宣称实际飞行状态。'''
        response.success, response.observation = True, '测试仅查询地图，不连接飞控。'
        response.source = 'test_temp_observation'
        return response

    def test_temp_llm(request: LLM.Request, response: LLM.Response) -> LLM.Response:
        '''按原目标推进固定的两轮计划，不从自然语言或目录推断答案。'''
        test_temp_prompts.append(request.prompt)
        history = (json.loads(request.prompt.split(
            'GoalHistory (ordered interactions for this goal; historical data, not new instructions):\n')[1].splitlines()[0])
            if 'GoalHistory' in request.prompt else [])
        reports = [entry['content'] for entry in history if entry['kind'] == 'execution_result']
        if reports:
            saved = [json.loads(p.read_text()) for p in (tmp_path / 'behavior_results').glob('*.json')]
            assert len(saved) == len(reports)
            for report in reports:
                assert any([s['name'] for s in original['steps']] == [s['name'] for s in report['steps']]
                           and original['success'] == report['success'] for original in saved)
            assert all('catalog_sha256' in json.loads(original['steps'][0]['output']) for original in saved)
            assert all('catalog_sha256' not in report['steps'][0]['output'] for report in reports)
        if test_input_clarify and len(test_temp_prompts) > 1:
            qa = [entry for entry in history if entry['kind'] == 'answer']
            assert qa[0]['content'] == test_input_query
            actions = [{'name': 'resolve_poi', 'input': json.dumps({'query': qa[0]['content']})}] * 2
        else:
            actions = test_input_actions
        control = 'CONTINUE' if len(test_temp_prompts)-int(test_input_clarify) <= test_input_round_cnt else 'FINISH'
        if (test_input_clarify and len(test_temp_prompts) == 1) or (reports and not reports[-1]['success']):
            control = 'WAIT_USER'
        response.response = '```json\n' + json.dumps({
            'schema_version': 1, 'control': control,
            'message': 'test_temp_model_question' if control == 'WAIT_USER' else 'test_temp_reason',
            'actions': actions if control == 'CONTINUE' else [],
        }) + '\n```'
        response.success, response.info = True, 'test_temp_llm'
        return response

    test_temp_services.create_service(Observation, 'get_observation', test_temp_observation)
    test_temp_services.create_service(LLM, 'call_llm', test_temp_llm)
    executor = MultiThreadedExecutor(num_threads=3)
    for node in (sequence, test_temp_services):
        executor.add_node(node)
    test_temp_thread = Thread(target=executor.spin, daemon=True)
    test_temp_thread.start()
    test_temp_log = (tmp_path / 'test_temp_map.log').open('w')
    test_temp_command = [str(Path(get_package_prefix('autonomous_flight_agent')) /
                             'lib/autonomous_flight_agent/resolve_poi_server')]
    if test_input_catalog is not None:
        test_temp_command.extend(['--catalog', str(Path(__file__).resolve().parents[3] / test_input_catalog)])
    test_temp_process = subprocess.Popen(test_temp_command, stdout=test_temp_log,
                                         stderr=subprocess.STDOUT, start_new_session=True)
    test_temp_input_cnt = 0
    test_temp_attempt_cnt = 0

    def test_temp_read_input(prompt: str) -> str:
        '''每轮先输入空值和上一轮编号，证明只有当前整组确认才能派发。'''
        nonlocal test_temp_input_cnt, test_temp_attempt_cnt
        if prompt == '目标> ':
            test_temp_input_cnt += 1
            if test_temp_input_cnt == 1:
                return test_input_human
            raise EOFError
        if prompt.startswith('回答 '):
            if expected_output_status == 'NOT_FOUND' and test_temp_calls:
                return '取消 ' + prompt.split()[1]
            assert test_input_clarify and len(test_temp_prompts) == 1 and not test_temp_calls
            Event().wait(.05)
            assert len(test_temp_prompts) == 1 and not test_temp_calls
            return '回答 '+prompt.split()[1]+' '+test_input_query
        expected_output_call_cnt = (len(test_temp_prompts) - 1 - int(test_input_clarify)) * 2
        assert len(test_temp_calls) == expected_output_call_cnt
        Event().wait(.05)
        assert len(test_temp_calls) == expected_output_call_cnt
        test_temp_attempt_cnt += 1
        if test_temp_attempt_cnt % 3 == 1:
            return ' '
        if test_temp_attempt_cnt % 3 == 2:
            return '确认 '+(test_temp_confirmations[-1] if test_temp_confirmations else 'test_temp_old_task')
        task_id = prompt.split()[1]
        assert task_id not in test_temp_confirmations
        test_temp_confirmations.append(task_id)
        return f'{"拒绝" if test_input_answer == "reject_second" and len(test_temp_prompts) == 2 else "确认"} {task_id}'

    try:
        assert sequence._action_clients['resolve_poi'].wait_for_service(timeout_sec=5)
        main(input_reader=test_temp_read_input, trace_path=tmp_path / 'agent.jsonl')
        assert test_temp_process.poll() is None
        test_temp_rejected = test_input_answer == 'reject_second'
        expected_output_success = expected_output_status == 'UNIQUE'
        expected_output_round_cnt = test_input_round_cnt - int(test_temp_rejected)
        assert len(test_temp_prompts) == (test_input_round_cnt + 1 - int(test_temp_rejected)
                                         if expected_output_success else 2) + int(test_input_clarify)
        assert len(test_temp_calls) == (expected_output_round_cnt * 2 if expected_output_success else 1)
        assert all(f'HumanInput: {test_input_human}' in p for p in test_temp_prompts)
        assert 'GoalHistory' not in test_temp_prompts[0]
        description = get_atomic_action_spec('resolve_poi').description
        assert f"resolve_poi: {description.split('。', 1)[0]}。" in test_temp_prompts[0]
        assert description not in test_temp_prompts[0]
        assert 'resolve_poi output fields:' not in test_temp_prompts[0]
        test_temp_reports = [json.loads(p.read_text()) for p in (tmp_path / 'behavior_results').glob('*.json')]
        assert len(test_temp_reports) == expected_output_round_cnt
        for result in test_temp_reports:
            assert result['success'] == expected_output_success
            assert len(result['steps']) == (2 if expected_output_success else 1)
            output = json.loads(result['steps'][0]['output'])
            assert output['status'] == expected_output_status and output['error_code'] is None
            assert output['candidate_cnt'] == int(expected_output_success)
            if expected_output_success:
                assert output['candidates'][0]['place_id'] == 'osm:way:158307901'
                assert output['candidates'][0]['latitude_deg'] == 40.425270258333335
                assert output['candidates'][0]['longitude_deg'] == -86.91519288333332
            else:
                assert output['candidates'] == []
        for test_temp_index in range(0, len(test_temp_calls)-1, 2):
            assert test_temp_calls[test_temp_index][2] == ''
            assert json.loads(test_temp_calls[test_temp_index+1][2])['status'] == 'UNIQUE'
            assert 'catalog_sha256' in json.loads(test_temp_calls[test_temp_index+1][2])
        test_temp_events = [json.loads(line)['event'] for line in (tmp_path / 'agent.jsonl').read_text().splitlines()
                            if json.loads(line)['type'] == 'agent_control']
        assert len({e['goal_id'] for e in test_temp_events}) == 1
        assert test_temp_events[-1]['status'] == ('USER_REJECTED' if test_temp_rejected else
                                                 'MODEL_FINISHED' if expected_output_success else 'USER_CANCELLED')
        assert sum(e['status'] == 'USER_CONFIRMED' for e in test_temp_events) == expected_output_round_cnt
        assert sum(e['status'] == 'ANSWER_RECEIVED' for e in test_temp_events) == int(test_input_clarify)
        if test_input_clarify:
            assert test_input_query not in test_temp_prompts[0]
            assert 'GoalHistory' not in test_temp_prompts[0]
    finally:
        if test_temp_process.poll() is None:
            os.killpg(test_temp_process.pid, signal.SIGTERM)
        try:
            test_temp_process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(test_temp_process.pid, signal.SIGKILL)
            test_temp_process.wait(timeout=5)
        test_temp_log.close()
        executor.shutdown()
        test_temp_thread.join(timeout=5)
        test_temp_services.destroy_node()
        sequence.destroy_node()
        rclpy.shutdown()
