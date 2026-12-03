const get=id=>document.getElementById(id);
let center=null,zoom=19,target=null,gps=null,ready=false;
let queryView=false,queryPoints=[],queryKey=null,reference=null;
function pixel(point){const scale=256*2**zoom,sin=Math.sin(point.lat*Math.PI/180);return{x:(point.lon+180)/360*scale,y:(.5-Math.log((1+sin)/(1-sin))/(4*Math.PI))*scale};}
function geographic(point){const scale=256*2**zoom,n=Math.PI-2*Math.PI*point.y/scale;return{lat:Math.atan(Math.sinh(n))*180/Math.PI,lon:point.x/scale*360-180};}
function place(id,point){const node=get(id);node.hidden=!point;if(!point)return;const p=pixel(point),c=pixel(center);node.style.left=(p.x-c.x+get('map').clientWidth/2)+'px';node.style.top=(p.y-c.y+get('map').clientHeight/2)+'px';}
function render(){
  if(!center)return;
  const c=pixel(center),width=get('map').clientWidth,height=get('map').clientHeight,left=c.x-width/2,top=c.y-height/2;
  get('tiles').replaceChildren();
  for(let x=Math.floor(left/256);x<=Math.floor((left+width)/256);x++)for(let y=Math.floor(top/256);y<=Math.floor((top+height)/256);y++){
    const img=document.createElement('img');img.src=`https://tile.openstreetmap.org/${zoom}/${x}/${y}.png`;img.alt='';img.draggable=false;img.style.left=(x*256-left)+'px';img.style.top=(y*256-top)+'px';get('tiles').append(img);
  }
  place('target',queryView?null:target);place('aircraft',gps);
  queryPoints.forEach((point,index)=>place('query-'+index,point));
  get('external').hidden=queryView&&!queryPoints.length;
  const point=queryView?center:target||center;get('external').href=`https://www.openstreetmap.org/?mlat=${point.lat}&mlon=${point.lon}#map=${zoom}/${point.lat}/${point.lon}`;
}
function decodeQuery(step){
  if(!step)return null;
  const value=JSON.parse(step.output),points=value.candidates;
  if(step.name!=='resolve_poi'||value.schema_version!==1||value.source!=='resolve_poi_server'||
     !['UNIQUE','AMBIGUOUS','NOT_FOUND','ERROR'].includes(value.status)||
     !Array.isArray(points)||value.candidate_cnt!==points.length)throw Error('查询结果格式无效');
  if((value.status==='UNIQUE'&&(points.length!==1||step.success!==true))||
     (value.status==='AMBIGUOUS'&&(points.length<2||step.success!==false))||
     (['NOT_FOUND','ERROR'].includes(value.status)&&(points.length!==0||step.success!==false)))throw Error('查询状态与候选不一致');
  return {status:value.status,points:points.map(point=>{
    const match=/^osm:(node|way|relation):([1-9][0-9]*)$/.exec(point.place_id);
    if(!match||typeof point.name!=='string'||!point.name.trim()||
       !Number.isFinite(point.latitude_deg)||Math.abs(point.latitude_deg)>Math.atan(Math.sinh(Math.PI))*180/Math.PI||
       !Number.isFinite(point.longitude_deg)||Math.abs(point.longitude_deg)>180)throw Error('地点坐标或标识无效');
    return {name:point.name,lat:point.latitude_deg,lon:point.longitude_deg,id:point.place_id,
            url:`https://www.openstreetmap.org/${match[1]}/${match[2]}`};
  })};
}
function displayQuery(message){
  const key=JSON.stringify([message.run_id,message.step]);
  if(key===queryKey)return;queryKey=key;
  queryPoints.forEach((_,index)=>get('query-'+index)?.remove());queryPoints=[];
  queryView=!!message.step;document.body.classList.toggle('query-mode',queryView);
  const info=get('queryInfo');info.hidden=!queryView;info.replaceChildren();
  try{
    const value=decodeQuery(message.step);
    if(!value){if(reference)center={...reference};}
    else{
      queryPoints=value.points;
      const label=document.createElement('div');
      label.textContent=value.status==='UNIQUE'?'找到一个地点（绿色标记）':value.status==='AMBIGUOUS'?`找到 ${queryPoints.length} 个候选，请进一步确认`:value.status==='NOT_FOUND'?'当前目录未找到匹配地点':'地点查询失败';
      info.append(label);
      queryPoints.forEach((point,index)=>{
        const pin=document.createElement('div');pin.id='query-'+index;pin.className='pin query';pin.title=point.name;
        pin.dataset.latitude=point.lat;pin.dataset.longitude=point.lon;pin.dataset.placeId=point.id;get('map').append(pin);
        const link=document.createElement('a');link.href=point.url;link.target='_blank';link.rel='noopener';
        link.textContent=`${point.name} · 纬度 ${point.lat.toFixed(8)}，经度 ${point.lon.toFixed(8)}`;info.append(link);
      });
      if(queryPoints.length){
        center={lat:queryPoints.reduce((sum,p)=>sum+p.lat,0)/queryPoints.length,lon:queryPoints.reduce((sum,p)=>sum+p.lon,0)/queryPoints.length};
        zoom=19;
        while(zoom>16){const points=queryPoints.map(pixel);if(Math.max(...points.map(p=>p.x))-Math.min(...points.map(p=>p.x))<get('map').clientWidth-60&&Math.max(...points.map(p=>p.y))-Math.min(...points.map(p=>p.y))<get('map').clientHeight-60)break;zoom--;}
      }
    }
  }catch(error){const text=document.createElement('div');text.textContent='查询结果不可用，未显示地点标记';info.append(text);}
  get('confirm').disabled=queryView||!target||!ready;
  if(queryView)get('status').textContent='查询标记只表示地点位置，不是飞行观察点，不会填入任务。';
  render();
}
get('map').onclick=event=>{if(queryView||!center||event.target.closest('button,a'))return;const bounds=get('map').getBoundingClientRect(),c=pixel(center);target=geographic({x:c.x+event.clientX-bounds.left-bounds.width/2,y:c.y+event.clientY-bounds.top-bounds.height/2});get('coordinates').textContent=`已选 WGS84：纬度 ${target.lat.toFixed(8)}，经度 ${target.lon.toFixed(8)}`;get('confirm').disabled=!ready;render();};
get('zoomIn').onclick=()=>{zoom=Math.min(20,zoom+1);render();};get('zoomOut').onclick=()=>{zoom=Math.max(16,zoom-1);render();};
get('center').onclick=()=>{if(gps){center={...gps};render();}};
document.querySelectorAll('[data-pan]').forEach(button=>button.onclick=()=>{if(!center)return;const [x,y]=button.dataset.pan.split(',').map(Number),c=pixel(center);center=geographic({x:c.x+x*128,y:c.y+y*128});render();});
get('confirm').onclick=()=>{if(!queryView&&target&&ready)parent.postMessage({type:'confirm-map-target',target:{name:get('name').value,latitude:target.lat,longitude:target.lon,altitude:Number(get('altitude').value)}},location.origin);};
window.addEventListener('message',event=>{if(event.origin===location.origin&&event.source===parent&&event.data?.type==='query-map-result')displayQuery(event.data);});
async function refresh(){try{const response=await fetch('/api/map'),value=await response.json();reference={lat:value.reference.latitude_deg,lon:value.reference.longitude_deg};if(!center){center={...reference};render();}ready=!value.error;get('status').textContent=queryView?'查询标记只表示地点位置，不是飞行观察点，不会填入任务。':value.error||'GPS 已就绪。先填写任务，再确认地图标记；点击发送后才执行。';get('confirm').disabled=queryView||!target||!ready;gps=ready?{lat:value.state.global.lat,lon:value.state.global.lon}:null;place('aircraft',gps);}catch(error){ready=false;gps=null;get('confirm').disabled=true;place('aircraft',null);if(!queryView)get('status').textContent='地图位置服务不可用';}}
new ResizeObserver(render).observe(get('map'));render();refresh();setInterval(refresh,1000);
