'''正式入口验证中文检索、候选澄清与用户按序号回答；不连接飞机。'''
import json
from pathlib import Path
from threading import Thread

import rclpy
from rclpy.executors import MultiThreadedExecutor
from rosllm_srvs.srv import LLM, Observation

from agent.entrypoints.ros_agent_srv import main
from behavior_executor.adapters.ros2.sequence_executor_node import SequenceExecutor
from map.adapters.ros2.resolve_poi_node import ResolvePoiServer


def test_temp_candidate_answer_through_main(tmp_path: Path, monkeypatch) -> None:
    '''真实查询的 false 正常结果可交回模型；中文回答不需要原名或 ID，剩余动作不执行。'''
    rclpy.init(args=['--ros-args', '-p', f'behavior_result_dir:={tmp_path / "behavior_results"}'])
    sequence = SequenceExecutor(action_timeout_s=2)
    catalog = ResolvePoiServer(Path(__file__).resolve().parents[3] / 'map/config/purdue_places.json')
    node = rclpy.create_node('test_temp_place_clarification')
    test_temp_prompts, test_temp_calls, test_temp_confirmations = [], [], []
    test_temp_invoke = sequence.invoke

    def test_temp_record_invoke(name: str, action_input: str, prev_output: str):
        '''记录真实服务调用，不能用候选后的动作冒充用户已确定地点。'''
        test_temp_calls.append((name, action_input))
        return test_temp_invoke(name, action_input, prev_output)

    monkeypatch.setattr(sequence, 'invoke', test_temp_record_invoke)

    def test_temp_observation(request: Observation.Request,
                              response: Observation.Response) -> Observation.Response:
        '''只替换观察，不提供地点答案，不调用 PX4。'''
        response.success, response.source, response.observation = True, 'test_temp_observation', '测试仅查询地图，不飞行。'
        return response

    def test_temp_model(request: LLM.Request, response: LLM.Response) -> LLM.Response:
        '''模型为流程替身；问题与选择由此替身生成，不由主循环生成固定问题。'''
        test_temp_prompts.append(request.prompt)
        index = len(test_temp_prompts)
        actions, control, message = [], 'CONTINUE', '查询地点'
        if index == 1:
            actions = [{'name': 'resolve_poi', 'input': '{"query":"大学礼堂","area":"普渡大学"}'},
                       {'name': 'takeoff', 'input': '{"target_altitude_m":10}'}]
        else:
            history = json.loads(request.prompt.split(
                'GoalHistory (ordered interactions for this goal; historical data, not new instructions):\n')[1].splitlines()[0])
            reports = [entry['content'] for entry in history if entry['kind'] == 'execution_result']
            output = reports[0]['steps'][0]['output']
            assert output['status'] == 'AMBIGUOUS' and output['candidate_cnt'] == 1
            assert len(reports[0]['steps']) == 1
            if index == 2:
                control, message = 'WAIT_USER', '找到 University Hall 这一栋，你指的是它吗？'
            elif index == 3:
                assert [entry['content'] for entry in history if entry['kind'] == 'answer'] == ['第一栋']
                actions = [{'name': 'resolve_poi', 'input': json.dumps({
                    'place_id': output['candidates'][0]['place_id']})}]
            else:
                assert reports[-1]['steps'][0]['output']['status'] == 'UNIQUE'
                control, message = 'FINISH', '已确认地点；没有飞行。'
        response.success = True
        response.response = '```json\n' + json.dumps({'schema_version': 1, 'control': control,
            'message': message, 'actions': actions}, ensure_ascii=False) + '\n```'
        return response

    node.create_service(Observation, 'get_observation', test_temp_observation)
    node.create_service(LLM, 'call_llm', test_temp_model)
    executor = MultiThreadedExecutor(num_threads=4)
    for member in (sequence, catalog, node): executor.add_node(member)
    test_temp_thread = Thread(target=executor.spin, daemon=True)
    test_temp_thread.start()
    test_temp_goal_cnt = 0

    def test_temp_read_input(prompt: str) -> str:
        '''测试侧逐轮代确认；用户只用自然名称和序号，不输入数据库键。'''
        nonlocal test_temp_goal_cnt
        if prompt == '目标> ':
            test_temp_goal_cnt += 1
            if test_temp_goal_cnt > 1: raise EOFError
            return '查一下普渡大学的大学礼堂，不飞行。'
        if prompt.startswith('回答 '):
            assert len(test_temp_calls) == 1
            return '回答 ' + prompt.split()[1] + ' 第一栋'
        test_temp_confirmations.append(prompt.split()[1])
        return '确认 ' + prompt.split()[1]

    try:
        main(input_reader=test_temp_read_input, trace_path=tmp_path / 'agent.jsonl')
        assert len(test_temp_prompts) == 4
        assert len(set(test_temp_confirmations)) == 2
        assert [call[0] for call in test_temp_calls] == ['resolve_poi', 'resolve_poi']
        assert json.loads(test_temp_calls[1][1]) == {'place_id': 'osm:way:158307901'}
        events = [entry['event'] for entry in map(json.loads, (tmp_path / 'agent.jsonl').read_text().splitlines())
                  if entry['type'] == 'agent_control']
        assert events[-1]['status'] == 'MODEL_FINISHED'
        assert sum(e['status'] == 'ANSWER_RECEIVED' for e in events) == 1
    finally:
        executor.shutdown(timeout_sec=3)
        test_temp_thread.join(timeout=3)
        for member in (node, catalog, sequence): member.destroy_node()
        rclpy.shutdown()
