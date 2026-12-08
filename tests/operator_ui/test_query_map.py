'''用生产 JS 验证查询标记及切换保护；DOM 替身不计作浏览器实测。'''
import subprocess
from pathlib import Path


def test_temp_query_markers_and_clearing() -> None:
    '''发现旧标记残留、擅取首个候选、非法坐标和查询标记变成飞行目标。'''
    test_temp_script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const nodes=new Map();
class Element{
 constructor(id){this.children=[];this.style={};this.dataset={};this.classList={toggle(){}};if(id)this.id=id;}
 set id(id){this.key=id;nodes.set(id,this);} get id(){return this.key;}
 append(...items){this.children.push(...items);} replaceChildren(){this.children=[];}
 remove(){nodes.delete(this.id);}
}
for(const id of ['map','tiles','external','target','aircraft','queryInfo','confirm','status'])new Element(id);
nodes.get('map').clientWidth=800;nodes.get('map').clientHeight=270;
const context=vm.createContext({document:{getElementById:id=>nodes.get(id)||null,
 createElement:()=>new Element(),body:new Element()}});
vm.runInContext(fs.readFileSync('operator_ui/map.js','utf8').split("get('map').onclick=")[0],context);
const point={place_id:'osm:way:1',name:'test_temp_building',latitude_deg:40.425,longitude_deg:-86.915};
function message(status,points,run='test_temp_run'){
 return {run_id:run,step:{name:'resolve_poi',success:status==='UNIQUE',
  output:JSON.stringify({schema_version:1,source:'resolve_poi_server',status,
                        candidates:points,candidate_cnt:points.length})}};
}
function show(input){context.input=input;vm.runInContext('displayQuery(input)',context);}
const count=()=>vm.runInContext('queryPoints.length',context);
show(message('UNIQUE',[point]));assert.equal(count(),1);
assert.equal(nodes.get('query-0').dataset.latitude,point.latitude_deg);
assert.equal(nodes.get('query-0').style.left,'400px');
assert.equal(nodes.get('confirm').disabled,true);assert.equal(vm.runInContext('target',context),null);
vm.runInContext('center={lat:1,lon:2}',context);show(message('UNIQUE',[point]));
assert.equal(vm.runInContext('center.lat',context),1); // identical polling keeps manual pan
show(message('AMBIGUOUS',[point,{...point,place_id:'osm:way:2',longitude_deg:-86.914}]));
assert.equal(count(),2);assert.ok(nodes.has('query-1'));
show(message('AMBIGUOUS',[point]));assert.equal(count(),1);
assert.equal(vm.runInContext('target',context),null);
assert.ok(nodes.get('queryInfo').children.length>0);
for(const status of ['NOT_FOUND','ERROR']){
 show(message('UNIQUE',[point]));show(message(status,[]));
 assert.equal(count(),0);assert.equal(nodes.has('query-0'),false);
}
for(const input of [message('UNIQUE',[{...point,latitude_deg:NaN}]),
 message('UNIQUE',[{...point,longitude_deg:181}]),message('UNIQUE',[point,point]),
 {run_id:'bad',step:{name:'resolve_poi',output:'not json'}}]){
 show(message('UNIQUE',[point]));show(input);assert.equal(count(),0);assert.equal(nodes.has('query-0'),false);
}
show(message('UNIQUE',[point]));show({run_id:'next',step:null});
assert.equal(count(),0);assert.equal(vm.runInContext('queryView',context),false);
'''
    subprocess.run(['node', '-e', test_temp_script], check=True, capture_output=True,
                   text=True, cwd=Path(__file__).resolve().parents[2])


def test_temp_parent_forwards_raw_result_and_discards_stale_load() -> None:
    '''只转发当前报告的最后查询步骤，旧异步响应不能挂到新运行下。'''
    test_temp_script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const sent=[],context=vm.createContext({location:{origin:'http://127.0.0.1'},
 document:{getElementById:()=>({contentWindow:{postMessage:(value,origin)=>sent.push({value,origin})}})}});
vm.runInContext(fs.readFileSync('operator_ui/app.js','utf8').split("$('video').addEventListener")[0],context);
vm.runInContext(`selected='current';data={report:{steps:[
 {name:'resolve_poi',output:'old'},{name:'capture_photo'},
 {name:'resolve_poi',output:'original-raw-response',success:true}]}};showQueryMap()`,context);
assert.equal(sent[0].value.step.output,'original-raw-response');assert.equal(sent[0].value.run_id,'current');
let resolve;context.api=()=>new Promise(r=>resolve=r);
vm.runInContext("selected='old';data=null",context);
const pending=context.load();vm.runInContext("selected='new';data=null",context);
resolve({id:'old'});
pending.then(async()=>{
 assert.equal(vm.runInContext('data',context),null);
 const next=context.load();vm.runInContext('sessionVersion++',context);
 resolve({id:'new'});await next;assert.equal(vm.runInContext('data',context),null);
});
'''
    subprocess.run(['node', '-e', test_temp_script], check=True, capture_output=True,
                   text=True, cwd=Path(__file__).resolve().parents[2])
