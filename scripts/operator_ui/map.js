const get=id=>document.getElementById(id);
let center=null,zoom=19,target=null,gps=null,ready=false;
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
  place('target',target);place('aircraft',gps);
  const point=target||center;get('external').href=`https://www.openstreetmap.org/?mlat=${point.lat}&mlon=${point.lon}#map=${zoom}/${point.lat}/${point.lon}`;
}
get('map').onclick=event=>{if(!center||event.target.closest('button,a'))return;const bounds=get('map').getBoundingClientRect(),c=pixel(center);target=geographic({x:c.x+event.clientX-bounds.left-bounds.width/2,y:c.y+event.clientY-bounds.top-bounds.height/2});get('coordinates').textContent=`已选 WGS84：纬度 ${target.lat.toFixed(8)}，经度 ${target.lon.toFixed(8)}`;get('confirm').disabled=!ready;render();};
get('zoomIn').onclick=()=>{zoom=Math.min(20,zoom+1);render();};get('zoomOut').onclick=()=>{zoom=Math.max(16,zoom-1);render();};
get('center').onclick=()=>{if(gps){center={...gps};render();}};
document.querySelectorAll('[data-pan]').forEach(button=>button.onclick=()=>{if(!center)return;const [x,y]=button.dataset.pan.split(',').map(Number),c=pixel(center);center=geographic({x:c.x+x*128,y:c.y+y*128});render();});
get('confirm').onclick=()=>{if(target&&ready)parent.postMessage({type:'confirm-map-target',target:{name:get('name').value,latitude:target.lat,longitude:target.lon,altitude:Number(get('altitude').value)}},location.origin);};
async function refresh(){try{const response=await fetch('/api/map'),value=await response.json();if(!center){center={lat:value.reference.latitude_deg,lon:value.reference.longitude_deg};render();}ready=!value.error;get('status').textContent=value.error||'GPS 已就绪。先填写任务，再确认地图标记；点击发送后才执行。';get('confirm').disabled=!target||!ready;gps=ready?{lat:value.state.global.lat,lon:value.state.global.lon}:null;place('aircraft',gps);}catch(error){ready=false;gps=null;get('confirm').disabled=true;place('aircraft',null);get('status').textContent='地图位置服务不可用';}}
new ResizeObserver(render).observe(get('map'));render();refresh();setInterval(refresh,1000);
