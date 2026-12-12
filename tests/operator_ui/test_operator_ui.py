'''验证 UI 薄桥的输入保真与忙碌保护；入口子进程为明确的测试替身。'''
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'operator_ui'))
import server
from bridge import AgentBridge


def test_temp_wait(test_input_check: Callable[[], bool]) -> None:
    '''有界等待真实管道事件，不依赖固定延时判定成功。'''
    test_temp_deadline = time.monotonic() + 5
    while not test_input_check():
        assert time.monotonic() < test_temp_deadline
        time.sleep(.01)


test_temp_wait.__test__ = False


def test_temp_input_preserved_and_busy_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    '''发现多行改写、重复派发及把普通 stdout 误当就绪信号的错误。'''
    test_temp_root = tmp_path / 'root'
    test_temp_run = test_temp_root / 'artifacts/live'
    test_temp_run.mkdir(parents=True)
    test_temp_child = tmp_path / 'test_temp_child.py'
    test_temp_child.write_text(
        "import os,sys,json\nfrom pathlib import Path\n"
        "os.write(int(os.environ['AFA_UI_READY_FD']),(json.dumps({'kind':'goal','id':None,'token':'test_temp_token'})+'\\n').encode())\n"
        "line=sys.stdin.readline()\nPath(sys.argv[1]).write_text(line)\n"
        "print('任务> AFA_INPUT_READY',flush=True)\n"
        "sys.stdin.read()\n")
    test_temp_received = tmp_path / 'test_temp_received.json'
    test_temp_popen = subprocess.Popen

    def test_temp_substitute_entry(test_input_command, **kwargs):
        '''仅替换 ros_agent_srv 入口；保留子进程、stdin 和专用就绪管道。'''
        return test_temp_popen([sys.executable, str(test_temp_child), str(test_temp_received)], **kwargs)

    monkeypatch.setattr(subprocess, 'Popen', test_temp_substitute_entry)
    test_temp_bridge = AgentBridge(test_temp_root, test_temp_run)
    try:
        test_temp_bridge.start()
        test_temp_wait(lambda: test_temp_bridge.status()['ready'])
        test_input_text = '  补拍桥塔横撑\n保留换行与末尾空格。  '
        test_temp_bridge.send({'text':test_input_text,'run_id':'live',**test_temp_bridge.status()['waiting']})
        test_temp_wait(test_temp_received.exists)
        import json
        assert json.loads(test_temp_received.read_text()) == test_input_text
        assert not test_temp_bridge.status()['ready']
        with pytest.raises(ValueError, match='未就绪或正在执行'):
            test_temp_bridge.send({'text':'第二条任务','run_id':'live','kind':'goal','id':None,'token':'test_temp_token'})
        assert len((test_temp_run / 'human_inputs.jsonl').read_text().splitlines()) == 1
    finally:
        test_temp_bridge.close()
        if test_temp_bridge.process:
            test_temp_bridge.process.wait(timeout=5)
        if test_temp_bridge.log:
            test_temp_bridge.log.close()


def test_temp_artifact_path_escape_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    '''拒绝通过目录回退或符号链接读取 artifacts 之外的内容。'''
    test_temp_artifacts = tmp_path / 'artifacts'
    test_temp_artifacts.mkdir()
    test_temp_outside = tmp_path / 'outside'
    test_temp_outside.mkdir()
    (test_temp_artifacts / 'link').symlink_to(test_temp_outside, target_is_directory=True)
    monkeypatch.setattr(server, 'ARTIFACTS', test_temp_artifacts)
    for test_input_path in ('../outside', 'link', '.'):
        with pytest.raises(ValueError):
            server.run_path(test_input_path)


def test_temp_new_input_does_not_reuse_previous_round(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    '''新输入等待模型时，不能把上一轮输出和成功报告挂到新任务下。'''
    test_temp_run = tmp_path / 'run'
    (test_temp_run / 'behavior_results').mkdir(parents=True)
    (test_temp_run / 'agent.jsonl').write_text(json.dumps({
        'type': 'llm_response', 'recorded_at': '2026-01-01T00:00:00+00:00',
        'response': '{"name":"capture_photo","input":"{}"}'}) + '\n')
    (test_temp_run / 'human_inputs.jsonl').write_text(json.dumps({
        'recorded_at': '2026-01-01T00:00:01+00:00', 'text': '新的任务'}) + '\n')
    test_temp_report = test_temp_run / 'behavior_results/old.json'
    test_temp_report.write_text('{"success":true,"steps":[]}')
    os.utime(test_temp_report, (1767225600, 1767225600))
    test_temp_result = test_temp_run / 'test_temp_result.json'
    test_temp_result.write_text('{"task_success":false}')
    os.utime(test_temp_result, (1767225600, 1767225600))
    monkeypatch.setattr(server, 'ARTIFACTS', tmp_path)
    test_temp_snapshot = server.snapshot('run')
    assert test_temp_snapshot['human'] == '新的任务'
    assert test_temp_snapshot['llm'] == {}
    assert test_temp_snapshot['actions'] == []
    assert test_temp_snapshot['report'] == {}
    assert test_temp_snapshot['result'] == {}


def test_temp_history_listed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    '''防止仿真关闭后，Baylands 会话和校园查询记录从只读列表消失。'''
    test_input_ids = ('older', 'baylands/visible_demo', 'baylands/sessions/session_01',
                      'purdue/query_live_02/test_temp_pytest/test_temp_round',
                      'purdue/clarification_live_01', 'purdue/web_interaction_02/live',
                      'purdue/tasks/test_temp_session')
    for test_input_id in test_input_ids:
        test_temp_dir = tmp_path / test_input_id
        test_temp_dir.mkdir(parents=True)
        (test_temp_dir / 'agent.jsonl').write_text('')
    monkeypatch.setattr(server, 'ARTIFACTS', tmp_path)
    assert {run['id'] for run in server.list_runs()} == set(test_input_ids)


def test_temp_terminal_human_input_from_actual_prompt(tmp_path: Path,
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    '''终端查询缺少 UI 输入文件时，从原始 prompt 保留实际输入而非显示未提交。'''
    test_temp_run = tmp_path / 'query'
    test_temp_run.mkdir()
    test_input_human = '查询 test_temp_building\n不要飞行。'
    (test_temp_run / 'agent.jsonl').write_text(json.dumps({
        'type': 'llm_response', 'recorded_at': '2026-01-01T00:00:00+00:00',
        'prompt': 'Observation: substitute\nHumanInput: ' + test_input_human,
        'response': ''}) + '\n')
    monkeypatch.setattr(server, 'ARTIFACTS', tmp_path)
    assert server.snapshot('query')['human'] == test_input_human


def test_temp_completed_baylands_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    '''完成报告与本轮录像必须能通过回放接口一起读取。'''
    test_temp_run = tmp_path / 'baylands/visible_demo'
    (test_temp_run / 'behavior_results').mkdir(parents=True)
    (test_temp_run / 'agent.jsonl').write_text('')
    (test_temp_run / 'behavior_results/report.json').write_text('{"success":true,"steps":[]}')
    (test_temp_run / 'test_temp_result.json').write_text('{"task_success":true}')
    (test_temp_run / 'baylands_flight.mp4').touch()
    monkeypatch.setattr(server, 'ARTIFACTS', tmp_path)
    test_temp_snapshot = server.snapshot('baylands/visible_demo')
    assert test_temp_snapshot['report']['success'] is True
    assert test_temp_snapshot['result']['task_success'] is True
    assert test_temp_snapshot['video'] == 'baylands/visible_demo/baylands_flight.mp4'


def test_temp_browser_verdict_preserves_failure() -> None:
    '''执行成功须明确显示，但不能覆盖独立任务失败或缺失报告。'''
    test_temp_script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync('operator_ui/app.js','utf8');
const context={};
vm.runInNewContext(source.split("$('video').addEventListener")[0],context);
for(const [goal,behavior,expected] of [
  [true,true,'执行成功'],[undefined,true,'执行成功'],[false,true,'任务未完成'],
  [true,false,'执行失败'],[true,undefined,'等待执行记录'],
]) assert.equal(context.executionVerdict(goal,behavior),expected);
'''
    subprocess.run(['node', '-e', test_temp_script], cwd=Path(__file__).resolve().parents[2],
                   check=True, capture_output=True, text=True)


@pytest.mark.parametrize(('test_input_detected', 'expected_output_ids'), [
    (True, ['second']),
    (False, ['first', 'second', 'third']),
    (None, ['first', 'second', 'third']),
])
def test_temp_observation_delivery_after_return(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, test_input_detected, expected_output_ids,
) -> None:
    '''返航报告不能覆盖此前的观察。按最后一次检出选择原图，零检出保留补拍。'''
    test_temp_run = tmp_path / 'run'
    test_temp_run.mkdir()
    rounds = []
    for photo_id in ('first', 'second', 'third'):
        image_path = test_temp_run / f'{photo_id}.png'
        image_path.touch()
        rounds.append({'photo_id': photo_id, 'image_path': str(image_path), 'result': {
            'decision': 'SUFFICIENT', 'finding': photo_id,
            'target_detected': False if photo_id == 'third' and test_input_detected else test_input_detected,
        }})
    report = {'success': True, 'steps': [{'name': 'inspect_target', 'success': True,
                                         'output': json.dumps({'rounds': rounds})}]}
    test_temp_return = {'success': True, 'steps': []}
    test_temp_events = [
        {'status': 'AWAITING_CONFIRMATION', 'task_id': 'observe'},
        {'status': 'EXECUTION_RETURNED', 'task_id': 'observe', 'execution_result': report},
        {'status': 'AWAITING_CONFIRMATION', 'task_id': 'return'},
        {'status': 'EXECUTION_RETURNED', 'task_id': 'return', 'execution_result': test_temp_return},
        {'status': 'MODEL_FINISHED', 'task_id': None, 'goal_outcome': 'MODEL_COMPLETED'},
    ]
    (test_temp_run / 'agent.jsonl').write_text(''.join(
        json.dumps({'type': 'agent_control', 'recorded_at': '2026-01-01T00:00:00+00:00',
                    'event': {'goal_id': 'goal', 'human_input': '检查并返航', **event}}) + '\n'
        for event in test_temp_events
    ))
    monkeypatch.setattr(server, 'ARTIFACTS', tmp_path)
    test_temp_snapshot = server.snapshot('run')
    assert test_temp_snapshot['report'] == test_temp_return
    assert test_temp_snapshot['goal_ended']
    assert [photo['id'] for photo in test_temp_snapshot['photos']] == expected_output_ids
