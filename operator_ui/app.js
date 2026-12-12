const $ = id => document.getElementById(id);
let selected = '', data = null, session = {}, polling = false;
let mapToken = null, mapTaskText = null, displayedWait = null, waitingToken = null, sessionVersion = 0, interactionBusy = false;
const originalTask = '帮我查一下那个地方的位置信息，不起飞、不拍照。';
const names = {takeoff:'起飞', goto:'飞往目标', resolve_poi:'查询地点', capture_photo:'拍摄新照片', inspect_image:'图像检测', inspect_target:'目标检查', rtl:'返航', land:'降落', hold:'悬停'};
const mediaUrl = path => '/media?path=' + encodeURIComponent(path);
const element = (tag, cls, text) => { const node = document.createElement(tag); node.className = cls || ''; if (text !== undefined) node.textContent = text; return node; };
async function api(path, body) {
  const options = body === undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json','X-Flight-UI':'1'},body:JSON.stringify(body)};
  const response = await fetch(path, options), result = await response.json();
  if (!response.ok) throw new Error(result.error || '请求失败'); return result;
}
function notify(text) { $('toast').textContent=text; $('toast').classList.remove('hidden'); setTimeout(()=>$('toast').classList.add('hidden'),4200); }
function title(id) { if(id===session.run_id) return '当前实时会话'; if(id.includes('bridge_original')) return '桥梁 · 原指令实测'; if(id.includes('bridge_capture')) return '桥梁 · 详细指令演示'; if(id.includes('m7_flight_demo')) return '仓库 · 单点拍照'; return id.replace(/_/g,' '); }
function liveSelected() { return selected && selected===session.run_id; }
function executionVerdict(goal, behavior) {
  return goal===false?'任务未完成':behavior===false?'执行失败':behavior===true?'执行成功':'等待执行记录';
}
function connection() {
  const w=liveSelected()&&session.ready?session.waiting:null,kind=w?.kind;
  displayedWait=w;
  $('connection').textContent=session.error||(!session.active?(session.enabled?'尚未连接':'只读记录回放'):kind==='answer'?'等待你回答':kind==='confirm'?'等待确认本轮动作':session.ready?'等待新目标':'正在处理');
  $('connect').disabled=!session.enabled||session.active;
  $('connect').textContent=session.active?'入口已连接':'连接真实入口';
  $('modeBadge').textContent=liveSelected()?'实时会话':'记录回放'; $('modeBadge').className='badge'+(liveSelected()?' live':'');
  if(w&&w.token!==waitingToken){if(kind==='answer'||(kind==='goal'&&waitingToken!==null))$('task').value='';waitingToken=w.token;}
  $('interaction').classList.toggle('hidden',!w||kind==='goal');
  $('interactionTitle').textContent=kind==='answer'?'模型需要补充信息':'请核对本轮完整动作';
  $('interactionMessage').textContent=w?.message||'';
  $('pendingActions').textContent=kind==='confirm'?JSON.stringify(w.actions,null,2):'';
  $('composerLabel').textContent=kind==='answer'?'回答模型的问题':kind==='confirm'?'本轮动作确认':'新目标';
  $('task').placeholder=kind==='answer'?'请填写对模型问题的回答':'描述目标和希望取得的结果，输入将原样提交。';
  $('actions').classList.toggle('hidden',kind==='confirm');
  $('task').classList.toggle('hidden',kind==='confirm');
  $('example').disabled=liveSelected()&&kind!=='goal';
  $('send').classList.toggle('hidden',kind==='confirm');
  $('send').textContent=!liveSelected()?'保存草稿':kind==='answer'?'发送回答':'提交目标';
  $('send').disabled=interactionBusy||(liveSelected()&&!w);
  for(const [id,show] of [['cancelQuestion',kind==='answer'],['confirmTask',kind==='confirm'],['rejectTask',kind==='confirm']]){
    $(id).classList.toggle('hidden',!show);$(id).disabled=interactionBusy||!w;
  }
  $('sendHint').textContent=!liveSelected()?'历史记录只读，草稿不会发送。':kind==='answer'?'回答后交回模型继续规划；等待期间不执行工具。':kind==='confirm'?'确认后执行整组动作；拒绝则结束当前目标。':'提交目标后由模型规划，每组动作执行前需要确认。';
}
async function sendWaiting(choice) {
  const w=displayedWait;
  if(!w||!liveSelected()||interactionBusy)return;
  const body={run_id:selected,token:w.token,kind:w.kind,id:w.id};
  if(choice)body.choice=choice;else body.text=$('task').value;
  if(w.kind==='goal'&&mapToken)body.map_token=mapToken;
  interactionBusy=true;sessionVersion++;connection();
  try{session=await api('/api/input',body);mapToken=null;await load();}
  catch(error){notify(error.message);}
  finally{interactionBusy=false;connection();}
}
async function listRuns() {
  const runs=await api('/api/runs'); $('runCount').textContent=runs.length; $('runs').replaceChildren();
  for(const run of runs){ const b=element('button','run'+(run.id===selected?' current':'')); b.append(element('strong','',title(run.id)),element('small','',run.id)); b.onclick=()=>select(run.id); $('runs').append(b); }
  return runs;
}
async function select(id) { selected=id;data=null;waitingToken=null;showQueryMap();await load(); await listRuns(); connection(); }
function showQueryMap() {
  const step=data?.report?.steps?.findLast(item=>item.name==='resolve_poi')||null;
  $('geographicMap').contentWindow.postMessage({type:'query-map-result',run_id:selected,step},location.origin);
}
async function load() {
  if(!selected)return;
  const requested=selected,version=sessionVersion,snapshot=await api('/api/run?id='+encodeURIComponent(requested));
  if(requested!==selected||version!==sessionVersion)return;
  data=snapshot;
  $('runTitle').textContent=title(selected); $('runSubtitle').textContent=liveSelected()?'任务原文接入既有 ros_agent_srv；状态时效与动作结果独立显示。':selected;
  $('human').textContent=data.human||'尚未提交任务。'; $('inputKind').textContent='本轮实际提交';
  const correction=data.correction?.original_instruction_was_submitted===false;
  $('scope').classList.toggle('hidden',!correction); $('scope').textContent='本轮输入包含人工展开的坐标与动作顺序，只验证执行链，未验证原任务的自主规划。';
  $('dialogue').replaceChildren();
  for(const event of data.dialogue||[]){
    if(event.status==='WAITING_FOR_ANSWER'&&liveSelected()&&session.waiting?.kind==='answer'&&session.waiting.id===event.question_id)continue;
    if(event.status==='WAITING_FOR_ANSWER'||event.status==='ANSWER_RECEIVED'){
      $('dialogue').append(element('div','message-label',event.status==='WAITING_FOR_ANSWER'?'模型提问':'回答'),element('div','human-message',event.question&&event.status==='WAITING_FOR_ANSWER'?event.question:event.answer));
    }
  }
  $('rawResponse').textContent=data.llm?.response||'尚无模型响应'; $('console').textContent=data.console||'这份历史记录没有 UI 入口终端日志；请查看模型响应与 Trace。';
  const goal=data.result?.task_success, behavior=data.report?.success;
  $('verdict').textContent=executionVerdict(goal, behavior);
  $('verdict').className='badge'+(goal===false||behavior===false?' fail':behavior===true?' success':'');
  const video=$('video'), current=data.video?mediaUrl(data.video):'';
  video.poster=data.poster?mediaUrl(data.poster):'';
  if(video.dataset.path!==current){video.dataset.path=current;if(current){video.src=current;video.load();}else{video.removeAttribute('src');video.load();}}
  const latestPhoto=data.photos.at(-1);
  if(latestPhoto)$('livePhoto').src=mediaUrl(latestPhoto.path);
  $('livePhoto').classList.toggle('hidden',!latestPhoto);
  video.classList.toggle('hidden',!current); $('emptyVideo').classList.toggle('hidden',!!current);
  $('viewerLabel').textContent=current?'本轮历史录像 · 非直播':'本轮没有历史录像';
  const events=[...data.safety,...(data.agent_events||[])].sort((a,b)=>Date.parse(a.recorded_at)-Date.parse(b.recorded_at));
  $('trace').replaceChildren(); $('traceCount').textContent=events.length;
  for(const record of events){ const reject=record.decision?.decision==='REJECT'; const recovery=(data.operator_recovery?.proposal_id&&(record.proposal?.proposal_id===data.operator_recovery.proposal_id||record.command?.proposal_id===data.operator_recovery.proposal_id))||(data.operator_recovery?.execution_id===record.result?.execution_id&&!!record.result?.execution_id);
    const row=element('details','trace-event'+(reject?' rejected':'')+(recovery?' recovery':'')),summary=element('summary');
    const action=record.proposal?.skill_name||record.command?.skill_name||'';
    summary.append(element('time','',new Date(record.recorded_at).toLocaleTimeString('zh-CN',{hour12:false})),element('span','event-tag',recovery?'独立恢复':record.decision?.decision||record.result?.status||record.type),element('span','',action+' '+(record.decision?.reason_codes||[]).join(', ')));
    row.append(summary,element('pre','',JSON.stringify(record,null,2))); $('trace').append(row);
  }
  if(!events.length)$('trace').append(element('p','empty-note','尚无观察、模型或飞行动作记录。'));
  $('media').replaceChildren(); $('photoCount').textContent=data.photos.length;
  for(const photo of data.photos){
    const a=element('a','media-card');a.href=mediaUrl(photo.path);a.target='_blank';a.rel='noopener';
    const img=element('img');img.src=a.href;img.alt='观察原图';
    const finding=Number.isInteger(photo.detection_cnt)
      ? (photo.detection_cnt===0?'未检出人物':`检出 ${photo.detection_cnt} 个人物候选框`)
      : photo.finding||(photo.inspection_incomplete?'检测未完成':'拍摄原图');
    a.append(img,element('div','',finding),element('p','',photo.id));$('media').append(a);
  }
  if(!data.photos.length)$('media').append(element('p','empty-note',data.goal_ended?'本次任务没有可交付照片。':'本次任务尚未交付照片。'));
  $('report').textContent=goal===false?'原任务未完成。动作服务成功不等于任务成功；人工恢复与 Agent 任务分别记录。':behavior===true?'动作执行报告已返回。请结合目标照片与独立状态证据判断任务是否完成。':'模型结果、执行记录和状态将随本轮更新。';
  if(data.goal_ended&&data.photos.length){
    const detected=data.photos.some(photo=>photo.target_detected===true);
    const lastStop=data.photos.at(-1).stop_reason;
    const conclusion=lastStop==='CAPTURE_LIMIT_REACHED'?'拍摄次数已用尽，扫描未完成':
      lastStop==='NOT_FOUND'||data.photos.every(photo=>photo.target_detected===false)?'未检出目标':'检出状态未完全确认';
    const summary=detected?'已检出目标，交付最后一张检出原图。':
      `${conclusion}，交付全部 ${data.photos.length} 张已拍原图。`;
    const show=element('button','','查看观察结果');
    show.type='button';show.onclick=()=>{
      document.querySelector('[data-tab="media"]').click();
      $('media').scrollIntoView({block:'nearest'});
    };
    $('report').append(element('p','',summary),show);
  }
  renderTime();showQueryMap();
}
function renderTime(){
  if(!data)return;
  const video=$('video'), cutoff=liveSelected()||!data.video_origin?Infinity:(data.video_origin+video.currentTime)*1000;
  const states=data.states.filter(r=>Date.parse(r.recorded_at)<=cutoff); const sample=liveSelected()?data.last_state:states.at(-1); const state=sample?.state;
  $('flightMode').textContent=state?.flight_mode||'—'; $('altitude').textContent=state?.position_ned_m?(-state.position_ned_m.z).toFixed(2):'—';
  $('battery').textContent=state?.battery_percent!=null?state.battery_percent.toFixed(0)+'%':'—'; $('armed').textContent=state?state.armed?'已解锁':'已上锁':'—'; $('landed').textContent=state?state.landed?'已落地':'空中':'—';
  const age=sample?(Date.now()-Date.parse(sample.recorded_at))/1000:Infinity;
  $('stateNote').textContent=liveSelected()?(age<2?'实测状态持续更新 · '+new Date(sample.recorded_at).toLocaleTimeString():'状态未就绪或已过期；请检查仿真和 ROS 服务。'):data.video_origin?'历史状态随录像时间近似对齐，不能作为当前飞行状态。':'历史最终状态 · 未与录像时间同步，不表示当前飞行状态。';
  $('actions').replaceChildren();
  data.actions.forEach((action,i)=>{const step=data.report?.steps?.[i];let status='等待执行',kind='';
    let output={};try{output=JSON.parse(step?.output||'{}');}catch(e){}
    const result=output.execution_id?data.safety.find(r=>r.result?.execution_id===output.execution_id):null;
    const decision=output.decision_id?data.safety.find(r=>r.decision?.decision_id===output.decision_id):null;
    const at=Date.parse((result||decision)?.recorded_at||'');
    if(step&&(!Number.isFinite(at)||at<=cutoff)){status=step.success?'最终成功':'最终失败';kind=step.success?' done':' failed';}
    else if(decision&&Date.parse(decision.recorded_at)<=cutoff){status='执行中';}
    else if(data.report?.success===false&&i>=data.report.steps.length){status='未执行';}
    const row=element('div','action'+kind),body=element('div','action-body'),heading=element('div','action-title');
    heading.append(element('span','',names[action.name]||action.name),element('em','',status)); body.append(heading,element('pre','',action.name+' '+action.input));
    row.append(element('span','action-index',i+1),body);$('actions').append(row);
  });
  if(!data.actions.length)$('actions').append(element('p','empty-note','本轮没有待执行动作。'));
}
$('video').addEventListener('timeupdate',renderTime);
$('geographicMap').addEventListener('load',showQueryMap);
$('connect').onclick=async()=>{try{session=await api('/api/connect',{});await select(session.run_id);notify('已启动现有真实入口，等待观察服务与输入就绪。');}catch(e){notify(e.message);}};
$('liveMode').onclick=async()=>{if(session.run_id)await select(session.run_id);else notify('服务器未配置实时环境，请以 --live-dir 启动。');};
$('composer').onsubmit=async event=>{event.preventDefault();const text=$('task').value;if(!text.trim())return;
  if(!liveSelected()){localStorage.setItem('flight_task_draft',text);notify('草稿已保存。');return;}
  if(displayedWait?.kind!=='confirm')await sendWaiting();
};
$('confirmTask').onclick=()=>{if(displayedWait?.kind==='confirm')sendWaiting('confirm');};
$('rejectTask').onclick=()=>{if(displayedWait?.kind==='confirm')sendWaiting('reject');};
$('cancelQuestion').onclick=()=>{if(displayedWait?.kind==='answer')sendWaiting('cancel');};
$('task').addEventListener('input',()=>{mapToken=null;mapTaskText=null;});
window.addEventListener('message',async event=>{
  if(event.origin!==location.origin||event.source!==$('geographicMap').contentWindow||event.data?.type!=='confirm-map-target')return;
  try{
    const baseText=mapTaskText??$('task').value;
    const confirmation=await api('/api/map-target',{...event.data.target,task:baseText});
    $('task').value=confirmation.text;mapToken=confirmation.token;mapTaskText=baseText;
    notify('地图标记已确认。请核对任务框中的地点与高度，再发送执行。');
  }catch(error){notify(error.message);}
});
$('example').onclick=()=>{$('task').value=originalTask;}; $('task').value=localStorage.getItem('flight_task_draft')||'';
document.querySelectorAll('.tab').forEach(button=>button.onclick=()=>{document.querySelectorAll('.tab').forEach(b=>b.classList.toggle('selected',b===button));document.querySelectorAll('.tab-body').forEach(p=>p.classList.toggle('hidden',p.id!==button.dataset.tab));});
async function refresh(){if(polling||interactionBusy)return;polling=true;const version=sessionVersion;try{const next=await api('/api/status');if(version!==sessionVersion)return;session=next;connection();if(liveSelected())await load();}catch(e){$('connection').textContent='本地服务不可达';}finally{polling=false;}}
(async()=>{try{session=await api('/api/status');const runs=await listRuns();const requested=new URLSearchParams(location.search).get('run');const first=requested?runs.find(r=>r.id===requested):runs.find(r=>r.id===session.run_id)||runs[0];if(first)await select(first.id);else if(requested)notify('指定运行记录不存在');connection();setInterval(refresh,1400);}catch(e){notify(e.message);}})();

let framesPolling=false;
async function refreshFrames(){
  if(framesPolling)return;framesPolling=true;
  try{
    const frames=await api('/api/live-frames');
    for(const source of ['gazebo','camera']){
      const frame=frames[source],image=$(source+'Live');
      $(source+'Status').textContent=frame.available?'实时 · '+new Date(frame.updated_at*1000).toLocaleTimeString():'未连接或画面已过期';
      image.classList.toggle('hidden',!frame.available);$(source+'Empty').classList.toggle('hidden',frame.available);
      if(frame.available&&image.dataset.stamp!==String(frame.updated_at)){
        image.dataset.stamp=String(frame.updated_at);image.src='/live-frame?source='+source+'&t='+frame.updated_at;
      }
    }
  }catch(error){
    for(const source of ['gazebo','camera']){$(source+'Live').classList.add('hidden');$(source+'Empty').classList.remove('hidden');$(source+'Status').textContent='显示服务不可达';}
  }finally{framesPolling=false;}
}
for(const source of ['gazebo','camera'])$(source+'Live').onerror=()=>{$(source+'Live').classList.add('hidden');$(source+'Empty').classList.remove('hidden');$(source+'Status').textContent='图像读取失败，等待新帧';};
refreshFrames();setInterval(refreshFrames,200);
