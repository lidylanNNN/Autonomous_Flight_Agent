'''正式终端经四个独立生产进程完成真实模型查询；仅观察是替身。'''
from __future__ import annotations

import hashlib
import json
import os
import signal
import sqlite3
import subprocess
import time
from contextlib import ExitStack, closing
from pathlib import Path
from threading import Thread

import pytest
import rclpy
from ament_index_python.packages import get_package_prefix
from rclpy.executors import SingleThreadedExecutor
from rosllm_srvs.srv import LLM, AtomicAction, ExecuteBehavior, Observation

from tracing import TraceReplay


@pytest.mark.parametrize('test_input_model', [pytest.param('live', marks=pytest.mark.skipif(
    os.environ.get('FLIGHT_M7_LIVE_API') != '1', reason='需显式启用一次真实付费模型调用'))])
def test_temp_live_query_from_installed_terminal(tmp_path: Path, test_input_model: str) -> None:
    '''输入自然语言并确认实际列表，最多一次模型调用；不连接飞机或预设动作。'''
    test_temp_root = Path(__file__).resolve().parents[3]
    test_input_human = '请查一下普渡大学校园的 University Hall (UNIV) 在哪里，给我地点信息即可，不起飞、不拍照。'
    test_temp_env = os.environ.copy()
    assert test_temp_env.get('FLIGHT_LLM_API_KEY'), '没有密钥，未调用模型'
    test_temp_budget = Path(test_temp_env['FLIGHT_LLM_BUDGET_DB'])
    assert test_temp_budget.is_absolute() and test_temp_budget.is_file()
    test_temp_before = test_temp_budget_state(test_temp_budget)
    assert test_temp_before['pending'] == 0
    test_temp_processes = {}
    test_temp_commands = {}
    test_temp_result = {'model_mode': test_input_model, 'human_input': test_input_human,
                        'budget_before': test_temp_before,
                        'scope': 'installed terminal, real API, executor and independent map; '
                                 'observation substitute; no PX4, capture, detector or flight'}
    rclpy.init()
    test_temp_node = rclpy.create_node('test_temp_query_observation')

    def test_temp_observation(request: Observation.Request,
                              response: Observation.Response) -> Observation.Response:
        '''明确声明无飞控实测，不提供地点、坐标或选择工具的提示。'''
        response.success = True
        response.source = 'test_temp_observation'
        response.observation = '未连接 PX4/Gazebo，位置、姿态和电量均无实测数据。'
        return response

    test_temp_node.create_service(Observation, 'get_observation', test_temp_observation)
    test_temp_executor = SingleThreadedExecutor()
    test_temp_executor.add_node(test_temp_node)
    test_temp_thread = Thread(target=test_temp_executor.spin, daemon=True)
    test_temp_thread.start()
    try:
        with ExitStack() as test_temp_stack:
            for test_temp_role, test_temp_entry, test_temp_args in [
                ('llm', 'llm_node', []),
                ('sequence', 'sequence_executor', []),
                ('map', 'resolve_poi_server', ['--catalog', str(test_temp_root / 'map/config/purdue_places.json')]),
                ('agent', 'ros_agent_srv', ['--ros-args', '-p', f'agent_trace_path:={tmp_path / "agent.jsonl"}',
                                          '-p', f'behavior_result_dir:={tmp_path / "behavior_results"}',
                                          '-p', 'max_decisions:=1']),
            ]:
                if test_temp_role == 'agent':
                    for test_input_type, test_input_service in [
                        (LLM, 'call_llm'), (ExecuteBehavior, 'execute_behavior'),
                        (AtomicAction, 'resolve_poi'),
                    ]:
                        client = test_temp_node.create_client(test_input_type, test_input_service)
                        assert client.wait_for_service(timeout_sec=10), test_input_service
                        test_temp_node.destroy_client(client)
                prefix = Path(get_package_prefix('autonomous_flight_agent'))
                command = [str(prefix / 'lib/autonomous_flight_agent' / test_temp_entry), *test_temp_args]
                test_temp_commands[test_temp_role] = command
                env = test_temp_env.copy()
                if test_temp_role != 'llm':
                    env.pop('FLIGHT_LLM_API_KEY', None)
                log = test_temp_stack.enter_context((tmp_path / f'test_temp_{test_temp_role}.log').open('w'))
                process = subprocess.Popen(command, env=env, stdin=subprocess.PIPE, text=True,
                                           stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                test_temp_processes[test_temp_role] = process
                test_temp_stack.callback(test_temp_stop, process)
            process = test_temp_processes['agent']
            process.stdin.write(test_input_human+'\n')
            process.stdin.flush()
            test_temp_deadline = time.monotonic()+45
            while True:
                test_temp_events = []
                trace_path = tmp_path / 'agent.jsonl'
                if trace_path.exists():
                    for line in trace_path.read_text().splitlines():
                        try:
                            event = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if event.get('type') == 'agent_control':
                            test_temp_events.append(event['event'])
                pending = [e for e in test_temp_events if e['status'] == 'AWAITING_CONFIRMATION']
                if pending:
                    break
                assert process.poll() is None and time.monotonic() < test_temp_deadline
                time.sleep(.02)
            process.stdin.write('确认 '+pending[-1]['task_id']+'\n')
            process.stdin.close()
            process.stdin = None
            process.communicate(timeout=25)
            assert process.returncode == 0
            reply, = TraceReplay(tmp_path / 'agent.jsonl').iter_llm_response_records()
            (tmp_path / 'prompt.txt').write_text(reply.prompt)
            info = json.loads(reply.info)
            test_temp_result['model_info'] = info
            assert reply.success, reply.info
            assert info['source'] == 'deepseek_api' and info['response_id']
            assert info['budget_pending'] is False and info['usage']['total_tokens'] > 0
            assert test_input_human in reply.prompt and 'resolve_poi:' in reply.prompt
            assert '40.425270258333335' not in reply.prompt and 'osm:way:158307901' not in reply.prompt
            reports = list((tmp_path / 'behavior_results').glob('*.json'))
            assert len(reports) == 1
            result = json.loads(reports[0].read_text())
            test_temp_result['behavior_report'] = str(reports[0])
            test_temp_result['execution_result'] = result
            assert result['success'] and len(result['steps']) == 1
            step = result['steps'][0]
            assert step['name'] == 'resolve_poi' and step['success']
            output = json.loads(step['output'])
            assert output['status'] == 'UNIQUE' and output['candidate_cnt'] == 1
            assert output['candidates'][0]['place_id'] == 'osm:way:158307901'
            assert output['catalog_sha256'] == hashlib.sha256(
                (test_temp_root / 'map/config/purdue_places.json').read_bytes()).hexdigest()
            observations = tuple(TraceReplay(tmp_path / 'agent.jsonl').iter_observation_records())
            assert len(observations) == 2
            assert all(item.source == 'test_temp_observation' for item in observations)
            test_temp_result['output'] = output
            test_temp_result['passed'] = True
    finally:
        test_temp_executor.shutdown(timeout_sec=3)
        test_temp_thread.join(timeout=3)
        test_temp_node.destroy_node()
        rclpy.shutdown()
        test_temp_result.update(
            repository_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
            test_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            budget_after=test_temp_budget_state(test_temp_budget), commands=test_temp_commands,
            processes={name: {'pid': p.pid, 'returncode': p.returncode}
                       for name, p in test_temp_processes.items()})
        (tmp_path / 'test_temp_result.json').write_text(json.dumps(test_temp_result, ensure_ascii=False, indent=2))


def test_temp_budget_state(test_input_path: Path) -> dict:
    '''只读现有累计账本，不创建、清零或解除 pending 状态。'''
    with closing(sqlite3.connect(test_input_path.as_uri() + '?mode=ro', uri=True)) as db:
        spent, pending = db.execute('SELECT spent_cny, pending FROM budget WHERE id=1').fetchone()
    return {'spent_cny': spent, 'pending': pending}


def test_temp_stop(test_input_process: subprocess.Popen[str]) -> None:
    '''只回收本轮进程组，退出失败时有界强制清理。'''
    if test_input_process.poll() is None:
        os.killpg(test_input_process.pid, signal.SIGTERM)
        try:
            test_input_process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(test_input_process.pid, signal.SIGKILL)
            test_input_process.wait(timeout=5)
    if test_input_process.stdin is not None:
        test_input_process.stdin.close()


test_temp_budget_state.__test__ = False
test_temp_stop.__test__ = False
