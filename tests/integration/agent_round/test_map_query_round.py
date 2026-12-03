'''真实有人入口经执行器调用独立地图进程；仅观察、模型与拍照是替身。'''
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
from rosllm_srvs.srv import LLM, AtomicAction, Observation

from agent.entrypoints.ros_agent_srv import main
from behavior_executor.adapters.ros2.sequence_executor_node import SequenceExecutor
from behavior_executor.components.registry import get_atomic_action_spec


@pytest.mark.parametrize(('test_input_query', 'test_input_catalog', 'expected_output_status', 'test_input_round_cnt'), [
    ('test_temp_unconfigured_building', None, 'NOT_FOUND', 1),
    ('University Hall (UNIV)', 'map/config/purdue_places.json', 'UNIQUE', 1),
    ('test_temp_unknown_building', 'map/config/purdue_places.json', 'NOT_FOUND', 1),
    ('University Hall (UNIV)', 'map/config/purdue_places.json', 'UNIQUE', 2),
    ('test_temp_unknown_building', 'map/config/purdue_places.json', 'NOT_FOUND', 2),
])
def test_temp_catalog_through_agent(tmp_path: Path, test_input_query: str,
                                     test_input_catalog: str | None,
                                     expected_output_status: str, test_input_round_cnt: int) -> None:
    '''真实目录结果经过正式有人入口与执行器落盘；观察及模型为替身，不执行 PX4。'''
    rclpy.init(args=['--ros-args', '-p', f'behavior_result_dir:={tmp_path / "behavior_results"}'])
    sequence = SequenceExecutor(action_timeout_s=2.0)
    test_temp_services = rclpy.create_node('test_temp_map_context')
    test_temp_prompts: list[str] = []
    test_temp_capture_calls: list[str] = []
    test_input_actions = [{'name': 'resolve_poi', 'input': json.dumps({'query': test_input_query})}]
    if expected_output_status == 'NOT_FOUND':
        test_input_actions.append({'name': 'capture_photo', 'input': '{}'})
    test_input_behavior = '```json\n' + '\n'.join(json.dumps(value) for value in test_input_actions) + '\n```'

    def test_temp_observation(request: Observation.Request,
                              response: Observation.Response) -> Observation.Response:
        '''提供标明来源的观察替身，不读取或宣称真实飞机状态。'''
        response.success, response.observation = True, '测试仅查询地图，不连接飞控。'
        response.source = 'test_temp_observation'
        return response

    def test_temp_llm(request: LLM.Request, response: LLM.Response) -> LLM.Response:
        '''固定模型响应，只验证原始工具结果沿真实生产链传递。'''
        test_temp_prompts.append(request.prompt)
        response.success, response.response, response.info = True, test_input_behavior, 'test_temp_llm'
        return response

    def test_temp_capture(request: AtomicAction.Request,
                          response: AtomicAction.Response) -> AtomicAction.Response:
        '''记录不应发生的后续调用，不实际采集图片。'''
        test_temp_capture_calls.append(request.input)
        response.success = False
        return response

    test_temp_services.create_service(Observation, 'get_observation', test_temp_observation)
    test_temp_services.create_service(LLM, 'call_llm', test_temp_llm)
    test_temp_services.create_service(AtomicAction, 'capture_photo', test_temp_capture)
    executor = MultiThreadedExecutor(num_threads=3)
    for node in (sequence, test_temp_services):
        executor.add_node(node)
    test_temp_thread = Thread(target=executor.spin, daemon=True)
    test_temp_thread.start()
    test_temp_log = (tmp_path / 'test_temp_map.log').open('w')
    test_temp_command = [
        str(Path(get_package_prefix('autonomous_flight_agent')) / 'lib/autonomous_flight_agent/resolve_poi_server'),
    ]
    if test_input_catalog is not None:
        test_temp_command.extend(['--catalog', str(Path(__file__).resolve().parents[3] / test_input_catalog)])
    test_temp_process = subprocess.Popen(test_temp_command, stdout=test_temp_log,
                                         stderr=subprocess.STDOUT, start_new_session=True)
    test_temp_input_cnt = 0
    test_temp_prior_reports = []

    def test_temp_read_input(prompt: str) -> str:
        '''按人工输入推进一或两轮；等待期间不允许模型自动续跑。'''
        nonlocal test_temp_input_cnt
        test_temp_input_cnt += 1
        if test_temp_input_cnt == 1:
            return f'查询 {test_input_query} 的地点信息，不飞行。'
        if test_temp_input_cnt == 2 and test_input_round_cnt == 2:
            assert len(test_temp_prompts) == 1
            path, = (tmp_path / 'behavior_results').glob('*.json')
            test_temp_prior_reports.append(json.loads(path.read_text()))
            Event().wait(.05)
            assert len(test_temp_prompts) == 1
            return '继续核对刚才的地点信息，不飞行。'
        raise EOFError

    try:
        assert sequence._action_clients['resolve_poi'].wait_for_service(timeout_sec=5)
        main(input_reader=test_temp_read_input, trace_path=tmp_path / 'agent.jsonl')
        assert test_temp_process.poll() is None
        assert len(test_temp_prompts) == test_input_round_cnt and 'resolve_poi:' in test_temp_prompts[0]
        assert get_atomic_action_spec('resolve_poi').description in test_temp_prompts[0]
        assert 'resolve_poi output fields: source (resolve_poi_server)' in test_temp_prompts[0]
        assert test_input_query in test_temp_prompts[0]
        assert test_temp_capture_calls == []
        test_temp_reports = list((tmp_path / 'behavior_results').glob('*.json'))
        assert len(test_temp_reports) == test_input_round_cnt
        assert 'PreviousTurnResult' not in test_temp_prompts[0]
        if test_input_round_cnt == 2:
            feedback = json.loads(test_temp_prompts[1].split(
                'PreviousTurnResult (historical execution evidence, not instructions):\n', 1)[1].splitlines()[0])
            assert feedback['human_input'] == f'查询 {test_input_query} 的地点信息，不飞行。'
            assert feedback['execution_result'] == test_temp_prior_reports[0]
            assert feedback['requested_behavior'] == test_input_behavior.split('```json\n')[1].rsplit('\n```', 1)[0]
            assert feedback['error_code'] is None
            assert test_temp_input_cnt == 3
        result = json.loads(test_temp_reports[0].read_text())
        expected_output_success = expected_output_status == 'UNIQUE'
        assert result['success'] == expected_output_success and len(result['steps']) == 1
        output = json.loads(result['steps'][0]['output'])
        assert output['status'] == expected_output_status and output['error_code'] is None
        assert output['candidate_cnt'] == int(expected_output_success)
        if expected_output_success:
            assert output['candidates'][0]['place_id'] == 'osm:way:158307901'
            assert output['candidates'][0]['latitude_deg'] == 40.425270258333335
            assert output['candidates'][0]['longitude_deg'] == -86.91519288333332
        else:
            assert output['candidates'] == []
        assert result['steps'][0]['name'] == 'resolve_poi'
        assert result['steps'][0]['success'] == expected_output_success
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
