'''正式主循环与执行器的完整工具列表接线；模型、观察和动作业务使用替身。'''
import json
from functools import partial
from pathlib import Path
from threading import Thread

import pytest
import rclpy
from rclpy.executors import MultiThreadedExecutor
from rosllm_srvs.srv import LLM, AtomicAction, Observation

from agent.entrypoints.ros_agent_srv import main
from behavior_executor.adapters.ros2.sequence_executor_node import SequenceExecutor


@pytest.mark.parametrize('test_input_case', ['confirm', 'land', 'reject', 'unknown', 'capture_failure'])
def test_temp_tools_through_main(tmp_path: Path, test_input_case: str) -> None:
    '''确认前零调用，确认后整组执行；未知项整组拒绝、拍照失败不继续检测或返航。'''
    rclpy.init(args=['--ros-args', '-p', f'behavior_result_dir:={tmp_path / "behavior_results"}'])
    sequence = SequenceExecutor(action_timeout_s=2)
    test_temp_services = rclpy.create_node('test_temp_enabled_tools')
    test_temp_calls, test_temp_prompts = [], []
    test_temp_confirmation_cnt = 0
    test_temp_goal_sent = False
    test_input_actions = [
        {'name': 'resolve_poi', 'input': '{"query":"test_temp_name"}'},
        {'name': 'takeoff', 'input': '{"target_altitude_m":20}'},
        {'name': 'goto', 'input': '{"latitude_deg":40.42527,"longitude_deg":-86.91519,"altitude_m":20}'},
        {'name': 'hold', 'input': '{"duration_s":1}'},
        {'name': 'capture_photo', 'input': '{}'},
        {'name': 'inspect_image', 'input': '{"target_class":"person"}'},
        {'name': 'land' if test_input_case == 'land' else 'rtl', 'input': '{}'},
    ]
    if test_input_case == 'unknown':
        test_input_actions.append({'name': 'test_temp_unknown', 'input': '{}'})

    def test_temp_action(name: str, request: AtomicAction.Request,
                         response: AtomicAction.Response) -> AtomicAction.Response:
        '''保留实际 RPC 参数及前项结果，替代飞行、地图和视觉业务，不进入 Gate。'''
        test_temp_calls.append((name, request.input, request.prev_output))
        response.success = not (test_input_case == 'capture_failure' and name == 'capture_photo')
        response.output = json.dumps({'source': 'test_temp_action', 'name': name,
                                      'received_input': request.input})
        return response

    def test_temp_observe(request: Observation.Request,
                          response: Observation.Response) -> Observation.Response:
        '''观察不宣称真实飞行状态。'''
        response.success, response.source = True, 'test_temp_observation'
        response.observation = '工具接线替身，不连接 PX4/Gazebo。'
        return response

    def test_temp_decide(request: LLM.Request, response: LLM.Response) -> LLM.Response:
        '''首轮给完整列表，下一轮核对原始执行报告已进入 prompt 后结束。'''
        test_temp_prompts.append(request.prompt)
        if len(test_temp_prompts) == 2:
            history = json.loads(request.prompt.split(
                'GoalHistory (ordered interactions for this goal; historical data, not new instructions):\n')[1].splitlines()[0])
            report = [entry['content'] for entry in history if entry['kind'] == 'execution_result'][-1]
            assert [s['name'] for s in report['steps']] == [a['name'] for a in test_input_actions]
        response.success = True
        response.response = '```json\n' + json.dumps({
            'schema_version': 1, 'control': 'CONTINUE' if len(test_temp_prompts) == 1 else 'FINISH',
            'actions': test_input_actions if len(test_temp_prompts) == 1 else [],
            'message': 'test_temp_reason',
        }) + '\n```'
        return response

    for name in sequence._action_names:
        test_temp_services.create_service(AtomicAction, name, partial(test_temp_action, name))
    test_temp_services.create_service(Observation, 'get_observation', test_temp_observe)
    test_temp_services.create_service(LLM, 'call_llm', test_temp_decide)
    executor = MultiThreadedExecutor(num_threads=3)
    executor.add_node(sequence)
    executor.add_node(test_temp_services)
    test_temp_thread = Thread(target=executor.spin, daemon=True)
    test_temp_thread.start()

    def test_temp_read_input(prompt: str) -> str:
        '''提供一次目标；替身测试按当前任务编号确认或拒绝，不伪造真实用户确认。'''
        nonlocal test_temp_goal_sent, test_temp_confirmation_cnt
        if prompt == '目标> ':
            if test_temp_goal_sent:
                raise EOFError
            test_temp_goal_sent = True
            return 'test_temp_goal'
        assert not test_temp_calls
        test_temp_confirmation_cnt += 1
        return ('拒绝 ' if test_input_case == 'reject' else '确认 ') + prompt.split()[1]

    try:
        main(input_reader=test_temp_read_input, trace_path=tmp_path / 'agent.jsonl')
        assert 'Only capture_photo, goto, hold, inspect_image, land, resolve_poi, rtl, takeoff is enabled' in test_temp_prompts[0]
        test_temp_events = [json.loads(line)['event'] for line in (tmp_path / 'agent.jsonl').read_text().splitlines()
                            if json.loads(line)['type'] == 'agent_control']
        if test_input_case in {'reject', 'unknown'}:
            assert not test_temp_calls
            assert test_temp_confirmation_cnt == int(test_input_case == 'reject')
            assert test_temp_events[-1]['status'] == ('USER_REJECTED' if test_input_case == 'reject' else 'GOAL_FAILED')
        else:
            expected_output_actions = test_input_actions[:5] if test_input_case == 'capture_failure' else test_input_actions
            assert [(name, value) for name, value, _ in test_temp_calls] == [(a['name'], a['input']) for a in expected_output_actions]
            assert test_temp_confirmation_cnt == 1
            assert test_temp_calls[0][2] == ''
            for test_temp_index in range(1, len(test_temp_calls)):
                assert json.loads(test_temp_calls[test_temp_index][2]) == {
                    'source': 'test_temp_action', 'name': test_temp_calls[test_temp_index - 1][0],
                    'received_input': test_temp_calls[test_temp_index - 1][1]}
            assert len(test_temp_prompts) == (1 if test_input_case == 'capture_failure' else 2)
            assert test_temp_events[-1]['status'] == ('GOAL_FAILED' if test_input_case == 'capture_failure' else 'MODEL_FINISHED')
        assert not any(e['status'] == 'EXECUTION_REQUESTED' for e in test_temp_events[:next(
            (i for i, e in enumerate(test_temp_events) if e['status'] == 'USER_CONFIRMED'), len(test_temp_events))])
    finally:
        executor.shutdown(timeout_sec=3)
        test_temp_thread.join(timeout=3)
        test_temp_services.destroy_node()
        sequence.destroy_node()
        rclpy.shutdown()
