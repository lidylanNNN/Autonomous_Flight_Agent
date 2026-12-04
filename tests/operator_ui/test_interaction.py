'''网页等待位置的薄桥和展示回归；子进程替身不计作 Agent 端到端证据。'''
import json
import subprocess
import sys
from pathlib import Path

import pytest
from test_operator_ui import test_temp_wait

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'operator_ui'))
import server
from bridge import AgentBridge


def test_temp_waiting_input_bound_to_current_item(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    '''真实 stdin 管道验证回答/确认关联，过期、重复、跨会话不能增加派发。'''
    test_temp_root = tmp_path / 'root'
    test_temp_run = test_temp_root / 'artifacts/live'
    test_temp_run.mkdir(parents=True)
    test_temp_child = tmp_path / 'test_temp_child.py'
    test_temp_child.write_text("""import json,os,sys
from pathlib import Path
test_temp_run=Path(sys.argv[1])
def test_temp_ready(kind: str,item_id: str|None,token: str)->None:
 '''发送测试等待通知。'''
 os.write(int(os.environ['AFA_UI_READY_FD']),(json.dumps(dict(kind=kind,id=item_id,token=token))+'\\n').encode())
def test_temp_read()->str:
 '''记录被测 Bridge 实际写入的原文。'''
 value=json.loads(sys.stdin.readline())
 with (test_temp_run/'test_temp_received.jsonl').open('a') as f:f.write(json.dumps(value)+'\\n')
 return value
def test_temp_event(status: str,**kw: object)->None:
 '''只为替身入口生成当前等待记录。'''
 with (test_temp_run/'agent.jsonl').open('a') as f:f.write(json.dumps(dict(type='agent_control',event=dict(goal_id='test_temp_goal',human_input='test_temp_original',status=status,**kw)))+'\\n')
test_temp_ready('goal',None,'test_temp_goal_token')
test_temp_read()
test_temp_event('WAITING_FOR_ANSWER',question_id='test_temp_question',question='test_temp_model_question')
test_temp_ready('answer','test_temp_question','test_temp_answer_token')
test_temp_read()
test_temp_event('AWAITING_CONFIRMATION',task_id='test_temp_task',message='test_temp_reason',actions=[dict(name='resolve_poi',input='{}')])
test_temp_ready('confirm','test_temp_task','test_temp_confirm_token')
test_temp_read()
print('伪造普通 stdout 就绪消息',flush=True)
sys.stdin.read()
""")
    test_temp_popen = subprocess.Popen

    def test_temp_substitute_entry(command: list, **kwargs: object) -> subprocess.Popen:
        '''只替换主入口进程，保持实际专用管道与原文输入通道。'''
        return test_temp_popen([sys.executable, str(test_temp_child), str(test_temp_run)], **kwargs)

    monkeypatch.setattr(subprocess, 'Popen', test_temp_substitute_entry)
    bridge = AgentBridge(test_temp_root, test_temp_run)
    try:
        bridge.start()
        test_temp_wait(lambda: bridge.status()['ready'])
        bridge.send({'run_id':'live', **bridge.status()['waiting'], 'text':'test_temp_original'})
        test_temp_wait(lambda: bridge.status()['waiting'] is not None and bridge.status()['waiting']['kind']=='answer')
        waiting = bridge.status()['waiting']
        assert waiting['message']=='test_temp_model_question'
        test_input_request = {'run_id':'live', 'kind':'answer', 'id':waiting['id'], 'token':waiting['token'],
                              'text':'  University Hall (UNIV)\n保留原文  '}
        for test_input_change in ({'id':'test_temp_old'}, {'token':'test_temp_old'},
                                  {'run_id':'history'}, {'kind':'goal'}, {'text':' '}):
            with pytest.raises(ValueError): bridge.send({**test_input_request, **test_input_change})
            assert bridge.status()['ready']
        bridge.send(test_input_request)
        test_temp_wait(lambda: bridge.status()['waiting'] is not None and bridge.status()['waiting']['kind']=='confirm')
        with pytest.raises(ValueError): bridge.send(test_input_request)
        waiting = bridge.status()['waiting']
        assert waiting['actions']==[{'name':'resolve_poi','input':'{}'}]
        test_input_confirm = {'run_id':'live','kind':'confirm','id':waiting['id'],'token':waiting['token'],'choice':'confirm'}
        bridge.send(test_input_confirm)
        with pytest.raises(ValueError): bridge.send(test_input_confirm)
        test_temp_received = test_temp_run/'test_temp_received.jsonl'
        test_temp_wait(lambda: test_temp_received.exists() and len(test_temp_received.read_text().splitlines())==3)
        assert [json.loads(line) for line in test_temp_received.read_text().splitlines()]==[
            'test_temp_original','回答 test_temp_question '+test_input_request['text'],'确认 test_temp_task']
        submissions = [json.loads(line) for line in (test_temp_run/'human_inputs.jsonl').read_text().splitlines()]
        assert [item['kind'] for item in submissions]==['goal','answer','confirm']
        assert submissions[1]['text']==test_input_request['text'] and not bridge.status()['ready']
    finally:
        bridge.close()
        bridge.process.wait(timeout=5)


def test_temp_snapshot_keeps_goal_and_does_not_reuse_old_result(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    '''回答不能替换原目标；第二轮待确认列表不得挂上第一轮成功报告。'''
    test_temp_run = tmp_path/'live'
    (test_temp_run/'behavior_results').mkdir(parents=True)
    (test_temp_run/'human_inputs.jsonl').write_text('\n'.join(json.dumps(item) for item in [
        {'kind':'goal','text':'test_temp_original','recorded_at':'2026-01-01T00:00:00+00:00'},
        {'kind':'answer','text':'test_temp_answer','recorded_at':'2026-01-01T00:00:01+00:00'},
        {'kind':'confirm','text':'','recorded_at':'2026-01-01T00:00:02+00:00'}]))
    test_input_events = [
        {'status':'GOAL_STARTED','task_id':None},
        {'status':'AWAITING_CONFIRMATION','task_id':'first','actions':[{'name':'resolve_poi','input':'{}'}]},
        {'status':'EXECUTION_RETURNED','task_id':'first','execution_result':{'success':True,'steps':[]}},
        {'status':'AWAITING_CONFIRMATION','task_id':'second','actions':[{'name':'resolve_poi','input':'{"query":"new"}'}]},
    ]
    (test_temp_run/'agent.jsonl').write_text('\n'.join(json.dumps({'type':'agent_control',
        'recorded_at':'2026-01-01T00:00:03+00:00','event':{'goal_id':'test_temp_goal',
         'human_input':'test_temp_original',**event}}) for event in test_input_events))
    (test_temp_run/'behavior_results/old.json').write_text('{"success":true,"steps":[]}')
    monkeypatch.setattr(server,'ARTIFACTS',tmp_path)
    snapshot=server.snapshot('live')
    assert snapshot['human']=='test_temp_original' and snapshot['report']=={}
    assert snapshot['actions'][0]['input']=='{"query":"new"}'


def test_temp_browser_interaction_and_stale_status() -> None:
    '''生产 JS 显示完整列表，提交绑定已展示凭据，旧状态响应不覆盖新的提交。'''
    test_temp_script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const nodes=new Map();function node(id){if(!nodes.has(id))nodes.set(id,{value:'',classList:{toggle(){}},textContent:'',disabled:false});return nodes.get(id);}
const c=vm.createContext({document:{getElementById:node},setTimeout(){},location:{origin:'http://localhost'}});
const source=fs.readFileSync('operator_ui/app.js','utf8');
vm.runInContext(source.split("$('video').addEventListener")[0]+'\n'+source.slice(source.indexOf('async function refresh'),source.indexOf('(async()=>{try{session=')),c);
vm.runInContext(`selected='live';session={enabled:true,active:true,ready:true,run_id:'live',waiting:{kind:'confirm',id:'task-1',token:'token-1',message:'test_temp_reason',actions:[{name:'resolve_poi',input:'{"query":"test_temp_name"}'}]}};connection()`,c);
assert.ok(node('pendingActions').textContent.includes('test_temp_name'));
let posted,resolveStatus;c.api=(path,body)=>{if(body){posted=body;return Promise.resolve({active:true,ready:false,run_id:'live'});}return new Promise(r=>resolveStatus=r);};c.load=async()=>{};
(async()=>{
 const old=c.refresh();await c.sendWaiting('confirm');
 assert.equal(posted.id,'task-1');assert.equal(posted.token,'token-1');assert.equal(posted.run_id,'live');assert.equal(posted.choice,'confirm');
 resolveStatus({active:true,ready:true,run_id:'live',waiting:{kind:'confirm',id:'stale',token:'stale'}});await old;
 assert.equal(vm.runInContext('session.ready',c),false);
 vm.runInContext(`selected='history';connection()`,c);assert.equal(vm.runInContext('displayedWait',c),null);
})();
'''
    subprocess.run(['node','-e',test_temp_script],cwd=Path(__file__).resolve().parents[2],
                   check=True,capture_output=True,text=True)
