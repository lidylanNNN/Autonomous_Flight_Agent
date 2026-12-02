'''真实有人入口经执行器调用独立地图进程；仅观察、模型与拍照是替身。'''
import json
import os
import signal
import subprocess
from pathlib import Path
from threading import Thread

import pytest
import rclpy
from ament_index_python.packages import get_package_prefix
from rclpy.executors import MultiThreadedExecutor
from rosllm_srvs.srv import LLM, AtomicAction, Observation

from agent.entrypoints.ros_agent_srv import main
from behavior_executor.adapters.ros2.sequence_executor_node import SequenceExecutor


@pytest.mark.parametrize('test_input_model', ['stub'])
def test_temp_empty_catalog_through_agent(tmp_path: Path, test_input_model: str) -> None:
    '''正式空目录未命中后保存原始响应，不调用后续拍照；不执行 PX4。'''
    rclpy.init(args=['--ros-args', '-p', f'behavior_result_dir:={tmp_path / "behavior_results"}'])
    sequence = SequenceExecutor(action_timeout_s=2.0)
    test_temp_services = rclpy.create_node('test_temp_map_context')
    test_temp_prompts: list[str] = []
    test_temp_capture_calls: list[str] = []
    test_input_behavior = '```json\n' + '\n'.join(json.dumps(value) for value in [
        {'name': 'resolve_poi', 'input': '{"query":"test_temp_unconfigured_building"}'},
        {'name': 'capture_photo', 'input': '{}'},
    ]) + '\n```'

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
    test_temp_process = subprocess.Popen([
        str(Path(get_package_prefix('autonomous_flight_agent')) / 'lib/autonomous_flight_agent/resolve_poi_server'),
    ], stdout=test_temp_log, stderr=subprocess.STDOUT, start_new_session=True)
    test_temp_input_cnt = 0

    def test_temp_read_input(prompt: str) -> str:
        '''输入一次查询任务，再由 EOF 结束实际主循环。'''
        nonlocal test_temp_input_cnt
        test_temp_input_cnt += 1
        if test_temp_input_cnt == 1:
            return '查询 test_temp_unconfigured_building 的地点信息，不飞行。'
        raise EOFError

    try:
        assert sequence._action_clients['resolve_poi'].wait_for_service(timeout_sec=5)
        main(input_reader=test_temp_read_input, trace_path=tmp_path / 'agent.jsonl')
        assert test_temp_process.poll() is None
        assert len(test_temp_prompts) == 1 and 'resolve_poi:' in test_temp_prompts[0]
        assert 'resolve_poi output fields: source (resolve_poi_server)' in test_temp_prompts[0]
        assert 'test_temp_unconfigured_building' in test_temp_prompts[0]
        assert test_temp_capture_calls == []
        test_temp_reports = list((tmp_path / 'behavior_results').glob('*.json'))
        assert len(test_temp_reports) == 1
        result = json.loads(test_temp_reports[0].read_text())
        assert not result['success'] and len(result['steps']) == 1
        output = json.loads(result['steps'][0]['output'])
        assert output['status'] == 'NOT_FOUND' and output['error_code'] is None
        assert output['candidates'] == [] and output['candidate_cnt'] == 0
        assert result['steps'][0]['name'] == 'resolve_poi' and not result['steps'][0]['success']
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
