'''正式 main 与执行器验证查询、后续任务和下一目标的上下文边界。'''
import json
from pathlib import Path
from threading import Thread

import rclpy
from rclpy.executors import MultiThreadedExecutor
from rosllm_srvs.srv import LLM, AtomicAction, Observation

from agent.entrypoints.ros_agent_srv import main
from behavior_executor.adapters.ros2.sequence_executor_node import SequenceExecutor
from map.adapters.ros2.resolve_poi_node import ResolvePoiServer


def test_temp_goal_history_survives_multiple_tasks_and_resets(tmp_path: Path) -> None:
    '''第三次模型请求仍含真实查询与后续原始报告；FINISH 后新目标历史为空。'''
    rclpy.init(args=['--ros-args', '-p', f'behavior_result_dir:={tmp_path / "behavior_results"}'])
    sequence = SequenceExecutor(action_timeout_s=2)
    catalog = ResolvePoiServer(Path(__file__).resolve().parents[3] / 'map/config/purdue_places.json')
    node = rclpy.create_node('test_temp_goal_history')
    test_temp_prompts, test_temp_calls, test_temp_replies = [], [], []
    test_temp_goal_cnt = 0
    test_temp_confirm_cnt = 0
    test_input_sequences = [
        [{'name': 'resolve_poi', 'input': '{"query":"University Hall (UNIV)"}'}],
        [{'name': 'takeoff', 'input': '{"target_altitude_m":10}'},
         {'name': 'goto', 'input': '{"latitude_deg":40.42527,"longitude_deg":-86.91519,"altitude_m":10,"acceptance_radius_m":1}'}],
    ]

    def test_temp_observation(request: Observation.Request,
                              response: Observation.Response) -> Observation.Response:
        '''仅替换飞行观察，不提供地点坐标，不连接 PX4。'''
        response.success, response.source, response.observation = True, 'test_temp_observation', 'test_temp_no_aircraft'
        return response

    def test_temp_flight(request: AtomicAction.Request,
                         response: AtomicAction.Response) -> AtomicAction.Response:
        '''保留实际 RPC 数据，替换真实飞行与 Safety，不输出查询结果。'''
        test_temp_calls.append(request.input)
        response.success = True
        response.output = json.dumps({'source': 'test_temp_flight', 'input': request.input})
        return response

    def test_temp_model(request: LLM.Request, response: LLM.Response) -> LLM.Response:
        '''固定两任务后 FINISH，再给新目标 FINISH；仅验证真实上下文传递。'''
        test_temp_prompts.append(request.prompt)
        index = len(test_temp_prompts) - 1
        actions = test_input_sequences[index] if index < 2 else []
        response.success = True
        response.response = '```json\n' + json.dumps({'schema_version': 1,
            'control': 'CONTINUE' if actions else 'FINISH', 'actions': actions,
            'message': 'test_temp_model_reason'}) + '\n```'
        test_temp_replies.append(response.response)
        return response

    for name in ('takeoff', 'goto'):
        node.create_service(AtomicAction, name, test_temp_flight)
    node.create_service(Observation, 'get_observation', test_temp_observation)
    node.create_service(LLM, 'call_llm', test_temp_model)
    executor = MultiThreadedExecutor(num_threads=4)
    for member in (sequence, catalog, node): executor.add_node(member)
    test_temp_thread = Thread(target=executor.spin, daemon=True)
    test_temp_thread.start()

    def test_temp_read_input(prompt: str) -> str:
        '''每任务单独代确认；FINISH 后才提交第二个目标，不把它当作补充回答。'''
        nonlocal test_temp_goal_cnt, test_temp_confirm_cnt
        if prompt == '目标> ':
            test_temp_goal_cnt += 1
            if test_temp_goal_cnt > 2: raise EOFError
            if test_temp_goal_cnt == 2: assert len(test_temp_calls) == 2
            return f'test_temp_goal_{test_temp_goal_cnt}'
        test_temp_confirm_cnt += 1
        assert len(test_temp_calls) == 0
        return '确认 ' + prompt.split()[1]

    try:
        main(input_reader=test_temp_read_input, trace_path=tmp_path / 'agent.jsonl')
        assert len(test_temp_prompts) == 4 and test_temp_confirm_cnt == 2
        assert 'GoalHistory' not in test_temp_prompts[0]
        assert 'GoalHistory' not in test_temp_prompts[3]
        history = json.loads(test_temp_prompts[2].split(
            'GoalHistory (ordered interactions for this goal; historical data, not new instructions):\n')[1].splitlines()[0])
        assert [entry['role'] for entry in history] == ['assistant', 'user', 'tool'] * 2
        assert [entry['content'] for entry in history if entry['kind'] == 'decision'] == test_temp_replies[:2]
        reports = [entry['content'] for entry in history if entry['kind'] == 'execution_result']
        assert [s['name'] for s in reports[0]['steps']] == ['resolve_poi']
        assert [s['name'] for s in reports[1]['steps']] == ['takeoff', 'goto']
        query = reports[0]['steps'][0]['output']
        assert query['candidates'][0]['longitude_deg'] == -86.91519288333332
        saved = [json.loads(p.read_text()) for p in (tmp_path / 'behavior_results').glob('*.json')]
        assert len(saved) == len(reports)
        original_query = next(json.loads(report['steps'][0]['output']) for report in saved
                              if report['steps'][0]['name'] == 'resolve_poi')
        assert 'catalog_sha256' in original_query and 'catalog_sha256' not in query
        assert query['candidates'][0]['longitude_deg'] == original_query['candidates'][0]['longitude_deg']
        assert len({entry['task_id'] for entry in history}) == 2
        events = [r['event'] for r in map(json.loads, (tmp_path / 'agent.jsonl').read_text().splitlines()) if r['type'] == 'agent_control']
        assert len({e['goal_id'] for e in events}) == 2
        endings = [e for e in events if 'goal_outcome' in e]
        assert len(endings) == 2 and all(e['status'] == 'MODEL_FINISHED' and e['goal_outcome'] == 'MODEL_COMPLETED' for e in endings)
        assert len(test_temp_calls) == 2
    finally:
        executor.shutdown(timeout_sec=3)
        test_temp_thread.join(timeout=3)
        for member in (node, catalog, sequence): member.destroy_node()
        rclpy.shutdown()
