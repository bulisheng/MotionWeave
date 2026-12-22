import { $, qsa, neutral, clamp, rounded, group, sample, rest, images, box, frame, Viewport, Timeline } from './scene.js';
import {icon,icons} from './icons.js';
icons();
const session=document.querySelector('meta[name="mw-session"]').content;
const stage=new Viewport($('canvas')),timeline=new Timeline();
const byId=id=>group(p.bones,id), joint=()=>byId(selected), current=()=>p.clips.find(c=>c.name===clipId), active=()=>mode==='rig'?null:current();
const esc=s=>String(s).replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const validId=s=>/^[a-zA-Z][a-zA-Z0-9_-]{0,47}$/.test(s)&&!/^(con|prn|aux|nul|com\d|lpt\d)$/i.test(s);
const options=(pairs,sel)=>pairs.map(([value,title])=>'<option value="'+esc(value)+'" '+(value===sel?'selected':'')+'>'+esc(title)+'</option>').join('');
const selectedKey=()=>current().tracks[selected]?.find(k=>Math.abs(k.t-time)<.00001);
const unique=(base,list)=>{let n=1,key=base;const ids=new Set(list.map(s=>s.toLowerCase()));while(ids.has(key.toLowerCase()))key=base.slice(0,43)+'_'+n++;return key};
const promptName=base=>unique(base,p.clips.map(x=>x.name));
let p,assets,clipId,config,time=0,selected,tool='rotate',mode='animate',view='bone',playing=false,dirty=false,uid=0;
let ai='motion',busy=false,visionImage='',toastId,lastTick=0,hidden=new Set(),undo=[],redo=[],autoTimer,archive,provider='codex';
let allowMetered=false,characterMode='illustrate',beforeVision='codex';
let chosenLayer='',gesture=null,tDrag=null,closing=false,requestId=0;
const selectable=()=>$('dialog').open||['INPUT','TEXTAREA','SELECT'].includes(document.activeElement.tagName);
function toast(message,error=false){
  if($('dialog').open&&$('formError')){$('formError').textContent=message;return}
  $('toast').textContent=message;$('toast').hidden=false;$('toast').classList.toggle('error',error);
  clearTimeout(toastId);toastId=setTimeout(()=>$('toast').hidden=true,error?6500:3200)
}
function fail(e){if(e.name!=='AbortError')toast(e.message||String(e),true)}
async function api(name,data={},binary=false){
  let res;
  try{res=await fetch('/api/'+name,{method:'POST',headers:{'Content-Type':'application/json','X-MotionWeave':session},body:JSON.stringify(data)})}
  catch{throw new Error('本地服务未响应。请重新启动 MotionWeave，使用最近的本地草稿恢复。')}
  if(!res.ok){let err;try{err=(await res.json()).error}catch{}throw new Error(err||'操作失败 · '+res.status)}
  return binary?res.blob():res.json()
}
function act(id,handler){$(id).addEventListener('click',async e=>{try{await handler(e)}catch(err){fail(err)}})}
function switches(parent,attr,val){qsa('button',$(parent)).forEach(el=>el.classList.toggle('active',el.dataset[attr]===val))}
function mark(){
  uid++;dirty=true;$('saveState').textContent='有未保存的修改';
  $('undo').disabled=!undo.length;$('redo').disabled=!redo.length;
  clearTimeout(autoTimer);autoTimer=setTimeout(()=>saveDraft().catch(()=>{$('saveState').textContent='请保存工程'}),700)
}
async function database(){
  if(archive)return archive;
  archive=await new Promise((ok,no)=>{
    const r=indexedDB.open('MotionWeave',1);
    r.onupgradeneeded=()=>r.result.createObjectStore('session');
    r.onerror=()=>no(r.error);r.onsuccess=()=>ok(r.result)
  });return archive
}
async function saveDraft(){
  const token=uid,db=await database(),tx=db.transaction('session','readwrite');
  tx.objectStore('session').put({project:p,clip:clipId,at:Date.now()},'draft');
  tx.oncomplete=()=>{if(token===uid&&dirty)$('saveState').textContent='草稿已暂存'}
}
async function draft(){
  const db=await database();
  return new Promise((ok,no)=>{const req=db.transaction('session').objectStore('session').get('draft');req.onsuccess=()=>ok(req.result);req.onerror=()=>no(req.error)})
}
function snapshot(){return {p:structuredClone(p),clipId,selected,time,mode}}
function before(){undo.push(snapshot());if(undo.length>45)undo.shift();redo.length=0}
function modify(fn,refit=false){before();fn();mark();refresh(refit)}
async function historyStep(src,dst){
  if(!src.length||gesture||tDrag)return;
  pause();dst.push(snapshot());let v=src.pop();
  p=v.p;clipId=v.clipId;time=v.time;selected=v.selected;mode=v.mode;assets=await images(p);
  hidden.clear();$('filter').value='';mark();refresh(true)
}
async function loadProject(next,record=true,clip=null){
  const maps=await images(next);
  pause();if(record&&p)before();
  p=next;assets=maps;mode='animate';view='bone';hidden.clear();$('filter').value='';$('filter').hidden=true;
  selected=p.bones.find(b=>b.role==='armR')?.id||p.bones[1]?.id||'root';
  clipId=p.clips.find(c=>c.name===clip)?.name||p.clips[0].name;
  chosenLayer='';time=clipId==='wave'?rounded(current().duration*.5):0;
  if(record)mark();else{$('saveState').textContent='示例工程';dirty=false}
  syncRequestForProject()
  refresh(true);
  $('lanes').scrollTop=0;
  if(p.name==='Milo'&&clipId==='wave'){
    const visible=Math.floor($('lanes').clientHeight/timeline.rowH);
    $('lanes').scrollTop=timeline.rowH*Math.max(0,6-Math.floor(visible/2))
  }
  $('tree').querySelector('.on')?.scrollIntoView({block:'nearest'})
}
function draw(){
  if(!p)return;
  stage.draw(p,assets,active(),time,selected,playing,tool);
  timeline.head(time);
  $('time').innerHTML='<b>'+time.toFixed(2)+'</b> / '+current().duration.toFixed(2)+' s';
  syncFields()
}
function syncFields(){
  const b=joint(),f=mode==='rig'?b:sample(current().tracks[b.id],time);
  for(const el of qsa('[data-field]'))if(document.activeElement!==el)el.value=rounded(f[el.dataset.field],3);
  const on=!!selectedKey()&&mode==='animate';
  $('setKey').classList.toggle('on',on);
  $('removeKey').disabled=!on;$('setKey').disabled=$('addKey').disabled=mode!=='animate'
}
function refresh(refit=false){
  if(!p)return;
  const b=joint(),c=current();
  if(mode==='animate'&&tool==='pivot')tool='rotate';
  if(refit)stage.fit(p,active());
  $('projectTitle').innerHTML='<span>'+esc(p.title)+'</span>'+icon('arrow',14);
  document.title=p.title+' · MotionWeave';
  $('undo').disabled=!undo.length;$('redo').disabled=!redo.length;
  switches('modes','mode',mode);switches('tools','tool',tool);switches('treeTabs','view',view);
  $('toggleBones').classList.toggle('active',stage.bones||mode==='rig');
  $('toggleGrid').classList.toggle('active',stage.grid);$('onion').classList.toggle('active',stage.onion);
  $('play').innerHTML=icon(playing?'pause':'play');$('loop').classList.toggle('active',c.loop);
  $('stageClip').textContent=mode==='rig'?'绑定姿势':c.name;
  $('stageClip').classList.toggle('still',!playing);
  $('stageSource').textContent=mode==='rig'?'修改将作用于全部动画':c.source+' · '+(c.loop?'循环':'单次');
  $('timelineName').innerHTML=icon('clips')+'<span class="ell">'+esc(c.name)+'</span>'+icon('arrow',13);
  $('stats').textContent=p.bones.length+' 骨骼　'+p.parts.length+' 图层　'+p.clips.length+' 动画';
  $('status').textContent=mode==='rig'?'绑定模式 · 正在编辑初始姿势':'动画模式 · '+c.name+'  /  '+b.label;
  $('boneName').innerHTML=esc(b.label)+'<span>'+esc(b.id)+'</span>';
  $('fieldHint').textContent=mode==='rig'?'绑定模式下调整初始位置，点击铅笔可改父骨和角色。':'数值为相对初始姿势的偏移。修改会自动打帧。';
  $('gestureHint').textContent=playing?'空格暂停  ·  滚轮缩放':({rotate:'拖动部件旋转',move:'拖动关节平移',ik:'拖动手腕或脚部',pivot:'移动轴心，保留图层位置'})[tool]+'  ·  空白处拖动画布';
  $('partSettings').disabled=!p.parts.some(o=>o.bone===b.id);
  $('addBone').title=view==='bone'?'添加子骨骼':'添加图片';
  drawLists();timeline.draw(p,c,selected,time);draw()
}
function drawLists(){
  const filter=$('filter').value.toLowerCase(),tree=$('tree'),out=[];
  if(view==='bone'){
    const branch=(parent,indent)=>{
      for(const b of p.bones.filter(b=>b.parent===parent)){
        const kids=p.bones.some(o=>o.parent===b.id),on=b.id===selected;
        if(!filter||(b.label+' '+b.id).toLowerCase().includes(filter))
          out.push('<div class="item '+(on?'on':'')+'" data-bone="'+b.id+'" style="padding-left:'+(5+indent*13)+'px" title="'+esc(b.id+' · '+config.roles[b.role])+'"><span class="fold" data-fold="'+b.id+'">'+(kids?icon(hidden.has(b.id)?'right':'arrow',12):'')+'</span>'+icon(b.id==='root'?'center':'bone',14)+'<span class="ell">'+esc(b.label)+'</span>'+(current().tracks[b.id]?'<span class="idot"></span>':'')+'</div>');
        if(filter||!hidden.has(b.id))branch(b.id,indent+1)
      }
    };branch('',0)
  }else{
    for(const o of [...p.parts].reverse()){
      if(filter&&!o.id.toLowerCase().includes(filter))continue;
      out.push('<div class="item '+(o.bone===selected?'on':'')+'" data-bone="'+o.bone+'" data-part="'+o.id+'"><img alt="" src="'+assets.get(o.id).src+'"><span class="ell">'+esc(o.id)+'</span><span class="value">'+esc(config.roles[byId(o.bone).role])+'</span></div>')
    }
  }
  tree.innerHTML=out.join('')||'<div class="fine">没有匹配项</div>';
  $('clipCount').textContent=p.clips.length;
  $('clips').innerHTML=p.clips.map(c=>'<div class="item '+(c.name===clipId?'on':'')+'" data-clip="'+c.name+'" title="'+esc(c.prompt||c.source)+'">'+icon(c.source.includes(' · ')?'spark':c.loop?'loop':'play',14)+'<span class="ell">'+esc(c.name)+'</span><span class="value">'+c.duration.toFixed(2)+' s</span></div>').join('')
}
function choose(id,scroll=true){
  if(!id)return;
  selected=id;
  for(let b=joint();b?.parent;b=byId(b.parent))hidden.delete(b.parent);
  refresh();
  if(scroll)$('tree').querySelector('.on')?.scrollIntoView({block:'nearest'});
  const row=timeline.rows.findIndex(b=>b.id===id),list=$('lanes');
  if(row>=0&&!tDrag){
    const y=row*timeline.rowH;
    if(y<list.scrollTop||y+timeline.rowH>list.scrollTop+list.clientHeight)list.scrollTop=Math.max(0,y-list.clientHeight/2)
  }
}
function changeClip(id,play=false){
  pause();clipId=id;time=0;mode='animate';if(tool==='pivot')tool='rotate';refresh(true);
  $('clips').querySelector('.on')?.scrollIntoView({block:'nearest'});
  if(play)start()
}
function pause(){
  if(playing){playing=false;refresh()}
}
function start(){
  if(mode!=='animate'){mode='animate';if(tool==='pivot')tool='rotate';stage.fit(p,current())}
  if(time>=current().duration-.00001)time=0;
  playing=true;lastTick=performance.now();refresh();requestAnimationFrame(tick)
}
function tick(now){
  if(!playing)return;
  const c=current();
  time+=Math.min(.12,Math.max(0,now-lastTick)*.001)*Number($('speed').value);lastTick=now;
  if(time>=c.duration){
    if(!c.loop){time=c.duration;pause();return}
    time%=c.duration
  }
  draw();requestAnimationFrame(tick)
}
function seek(to){pause();time=clamp(rounded(to,6),0,current().duration);if(mode!=='animate'){mode='animate';refresh(true)}else draw()}
function writeAt(id,values){
  if(mode==='rig'){Object.assign(byId(id),values);return}
  const c=current(),list=c.tracks[id]??(c.tracks[id]=[]);
  const found=list.find(k=>Math.abs(k.t-time)<.00001);
  if(found)Object.assign(found,values);
  else{
    const f=sample(list,time);
    if(!list.length){
      if(time>.00001)list.push({...neutral,t:0});
      if(time<c.duration-.00001)list.push({...neutral,t:c.duration})
    }
    list.push({...f,...values,t:rounded(time,6)});list.sort((a,b)=>a.t-b.t)
  }
}
function addKey(){if(mode==='animate'){pause();if(!selectedKey())modify(()=>writeAt(selected,{}))}}
function removeKey(){
  const key=selectedKey();if(!key||mode==='rig')return;
  pause();modify(()=>{const list=current().tracks[selected];list.splice(list.indexOf(key),1);if(!list.length)delete current().tracks[selected]})
}
function setTool(value){tool=value;pause();if(tool==='pivot'){mode='rig';stage.bones=true;refresh(true)}else refresh()}
act('undo',()=>historyStep(undo,redo));act('redo',()=>historyStep(redo,undo));
act('play',()=>playing?pause():start());act('toStart',()=>seek(0));act('toEnd',()=>seek(current().duration));
act('loop',()=>modify(()=>current().loop=!current().loop));
act('toggleBones',()=>{stage.bones=!stage.bones;refresh()});
act('onion',()=>{stage.onion=!stage.onion;refresh()});act('toggleGrid',()=>{stage.grid=!stage.grid;refresh()});
act('fit',()=>refresh(true));act('zoomText',()=>refresh(true));act('zoomOut',()=>{stage.scaleBy(.8);draw()});act('zoomIn',()=>{stage.scaleBy(1.25);draw()});
act('setKey',addKey);act('addKey',addKey);act('removeKey',removeKey);
act('allTracks',()=>{timeline.expanded=!timeline.expanded;$('allTracks').querySelector('span').textContent=timeline.expanded?'全部轨道':'已打帧';refresh()});
act('resetPose',()=>{pause();modify(()=>writeAt(selected,mode==='animate'?neutral:{r:0,sx:1,sy:1}))});
act('search',()=>{const f=$('filter');f.hidden=!f.hidden;f.value='';if(!f.hidden)f.focus();drawLists()});
$('filter').oninput=drawLists;
$('tree').onclick=e=>{
  const row=e.target.closest('[data-bone]');if(!row)return;
  const id=row.dataset.bone;
  if(e.target.closest('[data-fold]')){hidden.has(id)?hidden.delete(id):hidden.add(id);drawLists();return}
  chosenLayer=row.dataset.part||'';choose(id,false)
};
$('tree').ondblclick=e=>{if(e.target.closest('[data-bone]'))view==='layer'?editLayer():editBone()};
$('clips').onclick=e=>{const el=e.target.closest('[data-clip]');if(el)changeClip(el.dataset.clip,true)};
$('clips').ondblclick=()=>editClip();
for(const b of qsa('[data-view]'))b.onclick=()=>{view=b.dataset.view;$('filter').value='';refresh()};
for(const b of qsa('[data-tool]'))b.onclick=()=>setTool(b.dataset.tool);
for(const b of qsa('[data-mode]'))b.onclick=()=>{pause();mode=b.dataset.mode;if(tool==='pivot'&&mode==='animate')tool='rotate';refresh(true)};
for(const el of qsa('[data-field]')){
  el.onfocus=()=>pause();
  el.onchange=()=>{
    const k=el.dataset.field, n=el.valueAsNumber;
    if(!Number.isFinite(n)){el.blur();syncFields();return}
    const v=k.startsWith('s')?clamp(n,.02,10):clamp(n,-8192,8192);
    modify(()=>writeAt(selected,{[k]:rounded(v)}));el.value=rounded(v,3)
  };
  el.onkeydown=e=>{if(e.key==='Enter')el.blur()}
}

const pos=(el,e)=>{const b=el.getBoundingClientRect();return {x:e.clientX-b.left,y:e.clientY-b.top}};
const angle=(a,b)=>Math.atan2(a.y-b.y,a.x-b.x);
const deg=r=>r*180/Math.PI;
const spin=d=>((d+540)%360)-180;
function initStage(e){
  if(!p||e.button===2)return;
  pause();
  let canvas=$('canvas'),start=pos(canvas,e),hit=stage.hit(p,start.x,start.y,assets,stage.bones||mode==='rig');
  const focus=stage.screen.get(selected);
  if(tool==='rotate'&&Math.abs(Math.hypot(start.x-focus.x,start.y-focus.y)-clamp(49*stage.zoom,28,74))<6&&(stage.bones||mode==='rig'))hit=selected;
  canvas.setPointerCapture(e.pointerId);
  if(!hit||e.button===1||e.altKey){
    gesture={start,pan:true,x:stage.ox,y:stage.oy};canvas.style.cursor='grabbing';return
  }
  choose(hit);
  const b=joint(),parent=byId(b.parent),grand=parent&&byId(parent.parent);
  let kind=tool;
  if(kind==='ik'&&(!grand||b.parent==='root'||!grand.parent)){
    toast('请选择手腕或脚部，再拖动以解算双骨链');return
  }
  const matrix=stage.matrix.multiply(stage.world.get(b.parent)).inverse(),startLocal=matrix.transformPoint(start);
  const q=stage.screen.get(hit),center=matrix.transformPoint(q);
  const orig={...(mode==='rig'?b:sample(current().tracks[hit],time))};
  if(kind==='rotate'&&Math.hypot(start.x-q.x,start.y-q.y)<6)kind='move';
  gesture={kind,matrix,start,startLocal,orig,center,changed:false,world:stage.world,screen:stage.screen,hit,parent,grand};
  if(kind==='pivot'){
    const attached=[...p.bones.filter(node=>node.parent===hit),...p.parts.filter(part=>part.bone===hit)];
    gesture.shift=attached.map(target=>({target,x:target.x,y:target.y}));
    gesture.local=stage.matrix.multiply(stage.world.get(hit)).inverse();
    gesture.anchor=gesture.local.transformPoint(start)
  }
  stage.dragging=true;draw()
}
function solve(g,q){
  const a=g.grand,b=g.parent,d=byId(g.hit),initial=g.world;
  const parentWorld=initial.get(a.parent),m=stage.matrix.multiply(parentWorld).inverse();
  const base=m.transformPoint(g.screen.get(a.id)),knee=m.transformPoint(g.screen.get(b.id)),tip=m.transformPoint(g.screen.get(d.id)),target=m.transformPoint(q);
  const dist=(p1,p2)=>Math.hypot(p1.x-p2.x,p1.y-p2.y);
  const l1=dist(base,knee),l2=dist(knee,tip);
  if(l1<.001||l2<.001)return;
  const radius=clamp(dist(target,base),Math.abs(l1-l2)+.00001,l1+l2-.00001);
  const bend=(knee.x-base.x)*(tip.y-knee.y)-(knee.y-base.y)*(tip.x-knee.x)>=0?1:-1;
  const beta=bend*Math.acos(clamp((radius**2-l1**2-l2**2)/(2*l1*l2),-1,1));
  const alpha=angle(target,base)-Math.atan2(l2*Math.sin(beta),l1+l2*Math.cos(beta));
  const baseAngle=angle(knee,base),endAngle=angle(tip,knee);
  if(!g.pose)g.pose=[a,b].map(bone=>mode==='rig'?bone.r:sample(current().tracks[bone.id],time).r);
  writeAt(a.id,{r:rounded(g.pose[0]+spin(deg(alpha-baseAngle)))});
  writeAt(b.id,{r:rounded(g.pose[1]+spin(deg(beta-endAngle+baseAngle)))})
}
$('canvas').onpointerdown=initStage;
$('canvas').onpointermove=e=>{
  if(!gesture)return;
  let g=gesture,q=pos($('canvas'),e),dx=q.x-g.start.x,dy=q.y-g.start.y;
  if(g.pan){stage.ox=g.x+dx;stage.oy=g.y+dy;draw();return}
  if(!g.changed&&Math.hypot(dx,dy)<2)return;
  if(!g.changed){before();g.changed=true;uid++}
  const point=g.matrix.transformPoint(q);
  if(g.kind==='rotate'){
    let rot=g.orig.r+spin(deg(angle(point,g.center)-angle(g.startLocal,g.center)));
    if(e.shiftKey)rot=Math.round(rot/15)*15;
    writeAt(g.hit,{r:rounded(clamp(rot,-8192,8192))})
  }else if(g.kind==='ik')solve(g,q);
  else if(g.kind==='pivot'){
    const dest=g.local.transformPoint(q),ox=dest.x-g.anchor.x,oy=dest.y-g.anchor.y;
    const nx=g.orig.x+point.x-g.startLocal.x,ny=g.orig.y+point.y-g.startLocal.y;
    if(Math.max(Math.abs(nx),Math.abs(ny))>8192||g.shift.some(o=>Math.abs(o.x-ox)>8192||Math.abs(o.y-oy)>8192))return;
    writeAt(g.hit,{x:rounded(nx),y:rounded(ny)});
    for(let o of g.shift){o.target.x=rounded(o.x-ox);o.target.y=rounded(o.y-oy)}
  }
  else writeAt(g.hit,{x:rounded(clamp(g.orig.x+point.x-g.startLocal.x,-8192,8192)),y:rounded(clamp(g.orig.y+point.y-g.startLocal.y,-8192,8192))});
  draw()
};
function endGesture(){
  if(!gesture)return;
  if(gesture.changed)mark();
  gesture=null;stage.dragging=false;$('canvas').style.cursor='crosshair';refresh()
}
$('canvas').onlostpointercapture=endGesture;
$('canvas').onpointercancel=endGesture;
$('canvas').addEventListener('wheel',e=>{
  e.preventDefault();const canvas=$('canvas'),q=pos(canvas,e);
  stage.scaleBy(Math.exp(clamp(-e.deltaY*.001,-.4,.4)),q.x-canvas.clientWidth/2,q.y-canvas.clientHeight/2);draw()
},{passive:false});
for(let el of [$('ruler'),$('trackCanvas')]){
  el.onpointerdown=e=>{
    if(!p||e.button!==0)return;
    pause();if(mode==='rig'){mode='animate';refresh(true)}
    let q=pos(el,e);
    const b=el.id==='trackCanvas'?timeline.rows[Math.floor(q.y/timeline.rowH)]:null;
    if(b){choose(b.id,false);if(q.x<timeline.left-9)return}
    let key=null;
    if(b)for(let k of current().tracks[b.id]||[])if(Math.abs(timeline.x(k.t)-q.x)<6&&(!key||Math.abs(timeline.x(k.t)-q.x)<Math.abs(timeline.x(key.t)-q.x)))key=k;
    tDrag={key,x:q.x,b};el.setPointerCapture(e.pointerId);seek(key?key.t:timeline.time(q.x));timeline.draw(p,current(),selected,time)
  };
  el.onpointermove=e=>{
    if(!tDrag||!el.hasPointerCapture(e.pointerId))return;
    const q=pos(el,e);
    if(!tDrag.key){seek(timeline.time(q.x));return}
    if(!tDrag.changed&&Math.abs(q.x-tDrag.x)<3)return;
    if(!tDrag.changed){before();tDrag.changed=true;uid++}
    const list=current().tracks[tDrag.b.id],i=list.indexOf(tDrag.key);
    const lo=i?list[i-1].t+.00001:0,hi=i+1<list.length?list[i+1].t-.00001:current().duration;
    if(hi<lo)return;
    let t=timeline.time(q.x);if(e.shiftKey)t=Math.round(t*30)/30;
    tDrag.key.t=rounded(clamp(t,lo,hi),6);seek(tDrag.key.t);timeline.draw(p,current(),selected,time)
  };
  el.onlostpointercapture=()=>{if(tDrag?.changed)mark();tDrag=null;refresh()};
  el.ondblclick=e=>{if(el.id==='trackCanvas'&&pos(el,e).x>timeline.left-9)addKey()}
}
function modal(title,body,buttons=[],width=450){
  $('pop').hidden=true;
  $('dialogTitle').textContent=title;$('dialog').style.width=width+'px';
  $('dialogBody').innerHTML=body+'<div id="formError"></div><div class="dialogActions"></div>';
  const side=$('dialogBody').querySelector('.dialogActions');
  for(let [label,cb,cls] of buttons){
    let b=document.createElement('button');b.textContent=label;b.className=cls||'';
    b.onclick=async()=>{b.disabled=true;try{if(await cb()!==false)$('dialog').close()}catch(err){fail(err)}finally{b.disabled=false}};
    side.append(b)
  }
  if(!$('dialog').open)$('dialog').showModal()
}
function menu(anchor,items){
  const pop=$('pop');pop.innerHTML='';
  for(let [sym,label,action] of items){
    const b=document.createElement('button');b.innerHTML=icon(sym)+esc(label);b.onclick=async()=>{pop.hidden=true;try{await action()}catch(e){fail(e)}};pop.append(b)
  }
  pop.hidden=false;
  const r=$(anchor).getBoundingClientRect();
  pop.style.top=Math.min(r.bottom+6,innerHeight-pop.clientHeight-10)+'px';
  pop.style.left=clamp(anchor==='export'?r.right-pop.offsetWidth:r.left,8,innerWidth-pop.offsetWidth-8)+'px'
}
window.addEventListener('pointerdown',e=>{if(!$('pop').contains(e.target))$('pop').hidden=true});
act('dialogClose',()=>$('dialog').close());
$('dialog').addEventListener('click',e=>{if(e.target===$('dialog')){let b=$('dialog').getBoundingClientRect();if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)$('dialog').close()}});
const field=(label,id,value,type='text',attrs='')=>'<label>'+label+'<input id="'+id+'" type="'+type+'" value="'+esc(value)+'" '+attrs+'></label>';
const select=(label,id,choices,val)=>'<label>'+label+'<select id="'+id+'">'+options(choices,val)+'</select></label>';
const val=id=>$(id).value.trim();
const numeric=(id,min=-8192,max=8192)=>{const n=$(id).valueAsNumber;if(!Number.isFinite(n)||n<min||n>max)throw Error('请输入 '+min+' 到 '+max+' 之间的数值');return n};
const safeName=(id,list=[])=>{let s=val(id);if(!validId(s)||Object.hasOwn(Object.prototype,s)||list.some(n=>n.toLowerCase()===s.toLowerCase()))throw Error('请用不重复的英文标识，以字母开头，可含数字、下划线、短横线，最长 48 位。');return s};
const checks=(label,id,on)=>'<label><input type="checkbox" id="'+id+'" '+(on?'checked':'')+'>'+label+'</label>';
function rename(){
  modal('工程设置',field('工程名称','title',p.title,'text','maxlength="50"')+field('导出标识','slug',p.name)+'<p>标识同时用于文件名和引擎节点名，请使用英文和数字。</p>',[['确定',()=>{
    const title=val('title'),name=safeName('slug');if(!title)throw Error('请填写工程名称');modify(()=>Object.assign(p,{title,name}))
  },'primary']])
}
function editClip(){
  pause();const c=current(),list=p.clips.filter(o=>o!==c).map(o=>o.name);
  const buttons=[];
  if(list.length)buttons.push(['删除',()=>{if(!confirm('从当前工程移除片段 '+c.name+'？可撤销。'))return false;modify(()=>{p.clips.splice(p.clips.indexOf(c),1);clipId=p.clips[0].name;time=0},true)},'error']);
  buttons.push(['创建副本',()=>{if(p.clips.length>=48)throw Error('最多 48 段动画');let copy=structuredClone(c);copy.name=promptName(c.name);modify(()=>{p.clips.push(copy);clipId=copy.name});changeClip(copy.name)}]);
  buttons.push(['应用',()=>{
    const name=safeName('clipName',list),duration=rounded(numeric('duration',.1,60),4),ratio=duration/c.duration;
    modify(()=>{for(let keys of Object.values(c.tracks))for(let f of keys)f.t=rounded(f.t*ratio,7);
      time=rounded(time*ratio,6);c.name=clipId=name;c.duration=duration;c.loop=$('repeat').checked},true)
  },'primary']);
  modal('编辑动画片段',field('名称','clipName',c.name)+field('时长 / 秒','duration',c.duration,'number','step=".1"')+
    checks('循环播放','repeat',c.loop)+'<p>更改时长会同比例缩放全部关键帧。</p><p><strong>'+esc(c.source)+'</strong><br>'+esc(c.prompt||'')+'</p>',buttons)
}
function newClip(){
  pause();const moves=Object.entries(config.moves).filter(([k])=>k!=='custom');
  modal('添加动画片段',select('起点','preset',[['blank','空白片段'],...moves],'blank')+
        field('名称','clipName',promptName('motion'))+field('时长 / 秒','duration',2,'number','step=".1"')+
        select('方向','side',[['right','画面右侧'],['left','画面左侧'],['both','两侧']],'right')+
        field('重复次数','times',1,'number')+field('幅度倍率','power',1,'number','step=".1"')+
        checks('循环播放','repeat',true),[['添加片段',async()=>{
    if(p.clips.length>=48)throw Error('最多 48 段动画');
    const name=safeName('clipName',p.clips.map(c=>c.name)),move=val('preset'),loop=$('repeat').checked;
    const seconds=numeric('duration',.3,15);
    let result=move==='blank'?{clip:{name,duration:seconds,loop,tracks:{},source:'手动'}}:await api('preset',{project:p,name,move,side:val('side'),times:numeric('times',1,6),power:numeric('power',.25,1.6),loop,seconds});
    modify(()=>{p.clips.push(result.clip);clipId=name;time=0},true);changeClip(name,move!=='blank');
    if(result.warnings?.length)setTimeout(()=>toast(result.warnings.join('，')),50)
  },'primary']]);$('preset').onchange=()=>$('clipName').value=promptName(val('preset')==='blank'?'motion':val('preset'))
}
act('newClip',newClip);act('editClip',editClip);act('timelineName',editClip);

const bonePairs=()=>p.bones.map(b=>[b.id,b.label+' · '+b.id]);
const rolePairs=()=>Object.entries(config.roles).filter(([r])=>r!=='root');
function addBone(){
  if(view==='layer'){uploadPart(false);return}
  if(p.bones.length>=81)throw Error('骨骼数已达到上限');
  pause();
  modal('新建子骨骼',field('显示名','jointLabel','新关节','text','maxlength="40"')+field('英文 ID','jointId',unique('joint',p.bones.map(b=>b.id)))+
    select('父骨','parent',bonePairs(),selected)+select('角色','role',rolePairs(),'other')+field('X','bx',0,'number')+field('Y','by',30,'number'),
    [['创建',()=>{
      const id=safeName('jointId',p.bones.map(b=>b.id)),label=val('jointLabel')||id,parent=val('parent'),role=val('role'),x=numeric('bx'),y=numeric('by');
      modify(()=>{p.bones.push({id,label,parent,role,...neutral,x,y});mode='rig';selected=id;hidden.clear()},true);choose(id)
    },'primary']])
}
function reparent(b,id){
  if(b.parent===id)return;
  const world=rest(p,null),local=world.get(id).inverse().multiply(world.get(b.id));
  const sx=Math.hypot(local.a,local.b),sy=Math.hypot(local.c,local.d);
  if(Math.abs(local.a*local.c+local.b*local.d)>.0001||Math.min(sx,sy)<.02||Math.max(sx,sy)>10)
    throw Error('重新绑定会产生切变或缩放越界，请先恢复父级等比缩放。');
  b.parent=id;Object.assign(b,{x:local.e,y:local.f,r:deg(Math.atan2(local.b,local.a)),sx,sy});
  const order=[],seen=new Set(['']);
  while(order.length<p.bones.length){
    const next=p.bones.find(o=>!seen.has(o.id)&&seen.has(o.parent));
    if(!next)throw Error('父子关系不能成环');
    order.push(next);seen.add(next.id)
  }
  p.bones=order
}
function editBone(){
  pause();const b=joint(),root=b.id==='root',family=new Set([b.id]);
  for(const other of p.bones)if(family.has(other.parent))family.add(other.id);
  const parents=bonePairs().filter(([k])=>!family.has(k)),buttons=[];
  if(!root&&family.size===1&&!p.parts.some(o=>o.bone===selected)){
    buttons.push(['删除空骨',()=>{
      if(!confirm('删除空骨和它的动画轨道？可撤销。'))return false;
      modify(()=>{p.bones.splice(p.bones.indexOf(b),1);for(const c of p.clips)delete c.tracks[b.id];selected=b.parent})
    },'error'])
  }
  buttons.push(['应用',()=>{
    const label=val('jointLabel')||b.id;
    before();
    try{
      if(!root){reparent(b,val('parent'));b.role=val('role')}
      b.label=label;mark();refresh(true)
    }catch(err){p=undo.pop().p;throw err}
  },'primary']);
  modal('骨骼设置 · '+b.id,field('显示名','jointLabel',b.label,'text','maxlength="44"')+(root?'':select('父骨','parent',parents,b.parent)+select('模型角色','role',rolePairs(),b.role)+
    '<p>角色决定自动动作如何控制这根骨骼。左右按画面方向。更换父骨会尽量保留绑定姿势，已有动画仍使用原相对值。</p>'),buttons)
}
function editLayer(){
  pause();const layers=p.parts.filter(o=>o.bone===selected);
  if(!layers.length)return;
  const o=layers.find(v=>v.id===chosenLayer)||layers[0],i=p.parts.indexOf(o);chosenLayer=o.id;
  const buttons=[['替换图片',()=>uploadPart(true)]];
  if(p.parts.length>1)buttons.push(['删除图层',()=>{
    if(!confirm('从工程移除当前图层？骨骼保留。'))return false;
    modify(()=>{p.parts.splice(i,1);assets.delete(o.id)},true)
  },'error']);
  buttons.push(['应用',()=>{
    const changes={bone:val('anchor'),x:numeric('px'),y:numeric('py'),r:numeric('pr'),w:numeric('pw',.1,4096),h:numeric('ph',.1,4096)};
    const index=Math.round(numeric('order',1,p.parts.length))-1;
    modify(()=>{Object.assign(o,changes);p.parts.splice(i,1);p.parts.splice(index,0,o);selected=o.bone},true)
  },'primary']);
  modal('编辑图层',select('当前图层','part',layers.map(v=>[v.id,v.id]),o.id)+select('绑定骨骼','anchor',bonePairs(),o.bone)+
    field('层序 · 从后向前','order',i+1,'number')+field('X 偏移','px',rounded(o.x),'number')+field('Y 偏移','py',rounded(o.y),'number')+
    field('旋转角度','pr',o.r,'number')+field('宽度','pw',o.w,'number')+field('高度','ph',o.h,'number')+
    '<p>偏移相对绑定骨骼，可调整图层与旋转中心的间距。</p>',buttons);
  $('part').onchange=()=>{chosenLayer=val('part');editLayer()}
}
function uploadPart(replace){
  $('art').dataset.replace=replace?chosenLayer:'';$('art').value='';$('art').click()
}
function fileData(file,limit=16){
  if(file.size>limit*1024*1024)throw Error('文件超过 '+limit+' MB');
  return new Promise((resolve,reject)=>{
    const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=()=>reject(new Error('读取文件失败'));reader.readAsDataURL(file)
  })
}
$('art').onchange=async()=>{
  const f=$('art').files[0];if(!f)return;
  try{
    const res=await api('import',{kind:'images',files:[{name:f.name,image:await fileData(f)}]});
    const input=res.project.parts[0],replace=group(p.parts,$('art').dataset.replace);
    if(!replace&&p.parts.length>=80)throw Error('最多 80 个图层');
    const im=new Image();im.src='data:image/png;base64,'+input.image;await im.decode();
    before();let id;
    if(replace){replace.image=input.image;id=replace.id}
    else{
      id=unique('part',p.parts.map(o=>o.id));const factor=Math.min(1,120/Math.max(input.w,input.h));
      p.parts.push({...input,id,x:0,y:0,bone:selected,w:input.w*factor,h:input.h*factor})
    }
    chosenLayer=id;assets.set(id,im);mark();refresh(true);editLayer()
  }catch(e){fail(e)}
};
act('addLayer',()=>uploadPart(false));act('partSettings',editLayer);act('editBone',editBone);act('addBone',addBone);
async function importFiles(files){
  if(!files.length)return;
  const file=files[0],ext=file.name.split('.').at(-1).toLowerCase();
  let data;
  if(ext==='json')data={kind:'project',project:JSON.parse(await file.text())};
  else if(['psd','zip'].includes(ext))data={kind:ext,data:await fileData(file,45)};
  else{
    if(files.reduce((n,f)=>n+f.size,0)>45*1024*1024)throw Error('导入图片总大小请控制在 45 MB 内');
    data={kind:'images',files:await Promise.all(files.map(async f=>({name:f.name,image:await fileData(f)})))}
  }
  const r=await api('import',data);
  await loadProject(r.project);toast(r.message||'已导入 '+p.parts.length+' 层，可以撤销');
  if(data.kind==='images'&&files.length===1)toast('已导入整图。需拆成可动部件时，请点右侧“拆图”。')
}
$('file').onchange=()=>importFiles([...$('file').files]).catch(fail);
act('open',()=>{$('file').value='';$('file').click()});
for(const type of ['dragenter','dragover'])window.addEventListener(type,e=>{if(e.dataTransfer.types.includes('Files')){e.preventDefault();$('drop').hidden=false}});
window.addEventListener('dragleave',e=>{if(!e.relatedTarget)$('drop').hidden=true});
window.addEventListener('drop',e=>{e.preventDefault();$('drop').hidden=true;if(!$('dialog').open)importFiles([...e.dataTransfer.files]).catch(fail)});
function download(file,name){
  const a=document.createElement('a');a.href=URL.createObjectURL(file);a.download=name;document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),30000)
}
async function save(){
  const doc=JSON.stringify(p),blob=new Blob([doc],{type:'application/json'}),name=p.name+'.mw.json';
  if(window.showSaveFilePicker){
    try{
      const handle=await window.showSaveFilePicker({suggestedName:name,types:[{description:'MotionWeave 工程',accept:{'application/json':['.json']}}]});
      const out=await handle.createWritable();await out.write(blob);await out.close();
      if(doc===JSON.stringify(p)){dirty=false;$('saveState').textContent='已保存'}
      toast('工程已保存');return
    }catch(err){if(err.name==='AbortError')return}
  }
  download(blob,name);toast('已请求下载，请确认浏览器下载结果。')
}
act('save',save);
async function exportZip(){
  const label=p.name,packet=await api('pack',{project:p,initial:clipId},true);
  download(packet,label+'-Spine42-Godot-Unity.zip');toast('已打包 '+p.clips.length+' 段动画，包含 Spine 4.2、Godot 和 Unity 文件')
}
async function previewGif(){
  const temp=document.createElement('canvas');temp.width=temp.height=480;
  let c=current(),rect=box(p,c),count=clamp(Math.round(c.duration*20),6,90),frames=[];
  toast('正在渲染 GIF…');
  for(let i=0;i<count;i++){
    frame(temp,p,assets,c,c.duration*i/(c.loop?count:count-1),rect);
    frames.push({image:temp.toDataURL('image/png').split(',')[1]})
  }
  const data=await api('gif',{interval:clamp(Math.round(c.duration*1000/count),20,1500),frames,loop:c.loop},true);
  download(data,p.name+'-'+c.name+'.gif');toast('已导出 GIF 预览')
}
function exportPNG(){
  const temp=document.createElement('canvas');temp.width=temp.height=1024;
  frame(temp,p,assets,active(),time,null,null);
  const name=p.name+'-'+clipId+'-'+rounded(time,3)+'.png';temp.toBlob(blob=>download(blob,name))
}
act('export',()=>menu('export',[['export','Spine 4.2 + Godot + Unity  ·  ZIP',exportZip],['clips','当前动画  ·  GIF',previewGif],['image','当前姿势  ·  透明 PNG',exportPNG]]));
act('projectTitle',()=>menu('projectTitle',[['pen','工程名称与导出标识',rename],['clock','恢复本机草稿',recover],['save','另存工程',save],['exit','关闭工作台',closeStudio]]));
async function recover(){
  const old=await draft();if(!old)return toast('当前地址下没有草稿');
  if(confirm('恢复 '+old.project.title+' 的暂存草稿？当前工程可用撤销找回。')){
    const result=await api('import',{kind:'project',project:old.project});await loadProject(result.project,true,old.clip)
  }
}
async function closeStudio(){
  if(busy)return toast('请等待模型返回后再退出');
  if(!confirm((dirty?'当前工程还未另存，关闭前会暂存草稿。':'')+'确定关闭本地服务？'))return;
  if(dirty){clearTimeout(autoTimer);await saveDraft()}
  await api('quit');closing=true;window.close();toast('工作台已关闭，可以关闭此页签')
}
act('samples',async()=>{
  pause();
  const cards=Object.entries(config.examples).map(([k,title])=>'<button disabled data-example="'+k+'"><canvas width="220" height="180"></canvas>'+esc(title)+'</button>').join('');
  modal('角色样例','<p>选择角色查看可编辑的骨骼和动画。更换后可以撤销。</p><div class="gallery">'+cards+'</div><p class="fine">首行均为真实模型生成样例。阿梨等公开测试素材来自 Kenney，采用 CC0 许可。</p>',[],700);
  for(const btn of qsa('[data-example]')){
    if(!$('dialog').open||!btn.isConnected)break;
    btn.disabled=true;
    const {project:data,initial}=await api('example',{key:btn.dataset.example});
    const map=await images(data),preview=initial?data.clips.find(c=>c.name===initial):null;
    frame(btn.querySelector('canvas'),data,map,preview,preview?preview.duration*.73:0,null,null);
    btn.disabled=false;btn.onclick=async()=>{$('dialog').close();await loadProject(data,true,initial);if(initial)start()}
  }
});

const modes={
  motion:{text:'先向观众鞠躬，再用右手挥两下。总长 4 秒，只播放一次。',label:'生成动画',samples:{'招手':'右手热情地打招呼，挥两次，3 秒循环。','跑跳组合':'先往右快速跑动，接着跳起，落地后鞠躬。总时长 4 秒，不循环。','蓄力出拳':'先下蹲蓄力，再向右用力打出一拳，时长 1.6 秒。只播放一次。'}},
  keys:{text:'左右耳朵先后轻抖两下，头向右歪，眨一次眼。保持双脚不动，2.4 秒循环。',label:'创作关键帧',samples:{'探头':'身体向左侧探出，头略后仰，保持半秒再缩回，3 秒。','歪头眨眼':'先歪头，轻眨眼，再慢慢回正，2 秒循环。','长短节奏':'先快速摆一次手臂，停顿，再慢慢摆一次，时长 3.2 秒。'}},
  illustrate:{text:'一只蓝色的小云鲸，橙色尾鳍，背着金色星星。身体缓慢漂浮，尾鳍上下轻摆，做成 3 秒循环。',label:'创建角色和动画',samples:{'小飞龙':'原创一只头大身小的红色幼龙，薄荷绿翅膀，拍打双翼，尾巴摇摆。','花园小精灵':'戴着向日葵花冠的种子小精灵，叶片手臂，绿白配色。微风吹过时眨眼摇晃。','蒸汽火车':'一台红色玩具火车，蓝色车顶，黄色车灯，烟筒冒烟，车轮缓慢转动。'}},
  design:{text:'做一只紫色的猫耳星际信使，红围巾、闪电胸章，表情好奇。',label:'创建角色工程',samples:{'橘色狐狸':'橘色狐狸头盔，天蓝色围巾，星星徽章，表情认真。','小熊':'薄荷色熊耳信使，粉色围巾，爱心徽章，睡眼惺忪。','飞行员':'白色宇航飞行员，绿色围巾，星球徽章，表情开心。'}},
  vision:{text:'按活动部位拆分正面角色，识别肩膀、髋部和脖子的旋转中心。',label:'拆分并绑定',samples:{}}
};
const defaultTexts=Object.fromEntries(Object.entries(modes).map(([k,v])=>[k,v.text]));
function syncRequestForProject(){
  for(const k of Object.keys(modes))modes[k].text=defaultTexts[k];
  if(p.brief){
    const d=p.brief,who=d.cast.find(c=>c.id===d.active);
    modes.keys.text=who.name+'，'+(who.acting||'缓慢呼吸再回到初始姿势')+'。保持标志物和关节连接，2.4 秒循环。';
    modes.motion.text=who.name+'，'+(who.acting||'做一次待机动作')+'。3 秒循环。';
    modes.illustrate.text=who.name+'，'+who.identity+'。'+who.outline+'。'+who.signature+'。'+who.acting;
    ai='keys'
  }else ai='motion';
  $('brief').value=modes[ai].text;changeAI(ai)
}
const display={codex:'Codex',gemini:'Gemini',local:'本地'};
const selectedModel=()=>config.models[provider];
function updatePanel(){
  const vision=ai==='vision';
  if(vision)provider='codex';
  $('designType').hidden=!['illustrate','design'].includes(ai);
  switches('designType','design',characterMode);
  $('provider').innerHTML=options(Object.entries(config.models).map(([k,v])=>[k,display[k]+'  ·  '+v]),provider);
  $('provider').disabled=vision||busy;
  $('led').style.background=config.available[provider]?'#6ce5cb':'#ecac6a';
  $('aiFileRow').hidden=!vision;
  const message=vision?'图片会发给 Codex。建议使用单人、透明背景 PNG。':
    ai==='illustrate'?'模型绘制部件、设置父骨和首段动画。建议 4 至 10 层，需使用云模型。':
    ai==='design'?'从 5 种头盔、8 种配色与徽章中组合原创信使。':
    ai==='keys'?'由模型直接写入关节轨道，可逐帧微调。':'组合 18 种基础动作，左右按画面方向。';
  $('aiNotice').textContent=message+(provider==='local'?' 全程离线。':provider==='gemini'?(allowMetered?' 可能按量计费。':' 按量调用未启用。'):' 使用订阅额度。');
  if(!busy){
    $('generate').innerHTML=icon('spark')+'<span>'+modes[ai].label+'</span><span class="hotkey">Ctrl ↵</span>';
    $('generate').disabled=false
  }
}
function changeAI(id){
  if(ai!=='vision'&&id==='vision')beforeVision=provider;
  if(ai==='vision'&&id!=='vision')provider=beforeVision;
  $('aiResult').hidden=true;
  modes[ai].text=$('brief').value||modes[ai].text;
  ai=id;switches('aiTabs','ai',ai==='illustrate'?'design':ai);$('brief').value=modes[ai].text;$('brief').oninput();
  $('suggestions').innerHTML='';$('suggestions').hidden=!Object.keys(modes[ai].samples).length;
  for(const [label,prompt] of Object.entries(modes[ai].samples)){
    const b=document.createElement('button');b.textContent=label;b.onclick=()=>{$('brief').value=prompt;$('brief').oninput();$('brief').focus()};
    $('suggestions').append(b)
  }
  updatePanel()
}
$('brief').oninput=()=>$('counter').textContent=$('brief').value.length+' / 900';
$('provider').onchange=()=>{provider=val('provider');$('aiResult').hidden=true;updatePanel()};
for(const el of qsa('[data-ai]'))el.onclick=()=>changeAI(el.dataset.ai==='design'?characterMode:el.dataset.ai);
for(const el of qsa('[data-design]'))el.onclick=()=>{characterMode=el.dataset.design;changeAI(characterMode)};
act('settings',()=>{
  modal('模型设置',field('Codex','codexId',config.models.codex)+field('Gemini','geminiId',config.models.gemini)+checks('允许本次会话调用可能按量计费的 Gemini','allowMetered',allowMetered)+
    '<p>实际可用模型由 CLI 账号决定。使用已登录的 Codex CLI 或 Gemini CLI，密钥不在编辑器里填写。绿色圆点表示已检测到程序，不能证明有可用额度。</p>'+
    '<p>本地模型 Qwen3 4B 通过 llama.cpp 运行，首次使用需要加载。空闲 4 分钟后释放。</p>'+
    '<p>云端仅接收描述和所需骨骼参数。选用拆图时需另行确认发送图片。请求失败不会转用其他服务。</p>',
    [['释放本地模型',async()=>{await api('release')}],['保存',()=>{
      for(const k of ['codex','gemini']){
        const v=val(k+'Id');if(!/^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,69}$/.test(v))throw Error('请填写有效模型 ID');
        config.models[k]=v;localStorage.setItem('mw.'+k,v)
      }allowMetered=$('allowMetered').checked;updatePanel()
    },'primary']],490)
});
act('pickImage',()=>{$('visionFile').value='';$('visionFile').click()});
$('visionFile').onchange=async()=>{
  try{const f=$('visionFile').files[0];if(!f)return;visionImage=await fileData(f);$('pickImage').textContent=f.name}catch(e){fail(e)}
};
function showResult(text,error=false){const dest=$('aiResult');dest.hidden=false;dest.classList.toggle('error',error);dest.textContent=text}
async function generate(){
  if(busy)return;
  const prompt=val('brief');
  if(!prompt)return toast('先输入动作或角色描述');
  if(ai==='illustrate'&&provider==='local')return showResult('本地模型可使用信使套件。自由绘制请切换 Codex 等长输出模型。',true);
  if(provider==='gemini'&&!allowMetered)return showResult('当前不使用按量计费服务。如需使用 Gemini，请在模型设置中单独开启。',true);
  if(!config.available[provider])return showResult('未检测到 '+display[provider]+'，请检查模型设置。',true);
  if(ai==='vision'&&!visionImage)return toast('请先选择要拆分的单张角色图片');
  const cost=provider==='gemini'?'Gemini 可能按 API 用量计费。':'将使用 Codex 当前订阅额度。';
  if(provider!=='local'&&!confirm(cost+(p.brief?'\n会包含当前岗位与角色设定的文字，不发送参考图。':'')+'\n'+(ai==='vision'?'将上传所选图片与描述，仅选择你有权使用的素材。':['design','illustrate'].includes(ai)?'仅发送角色描述及绘制规则。':'将发送动作描述、关节 ID、角色及所需变换参数，不发送图片。')+'\n本次调用 '+selectedModel()+'，是否继续？'))return;
  const req={mode:ai,provider,model:selectedModel(),prompt,name:promptName(ai==='motion'?'motion':'keys'),confirmCloud:provider!=='local',allowMetered:provider==='gemini'&&allowMetered};
  if(ai==='vision'){req.image=visionImage;req.confirmImage=true}
  if(ai==='motion'||ai==='keys')req.project=structuredClone(p);
  if(p.brief&&['motion','keys','illustrate'].includes(ai)&&provider!=='gemini')req.direction=structuredClone(p.brief);
  const revision=uid,id=++requestId,started=Date.now();
  busy=true;$('generate').disabled=true;$('generate').classList.add('busy');$('aiResult').hidden=true;
  updatePanel();qsa('[data-ai],[data-design]').forEach(el=>el.disabled=true);
  const notify=()=>$('generate').innerHTML=icon('spark')+'模型创作中 · '+Math.floor((Date.now()-started)/1000)+' s';
  notify();const timer=setInterval(notify,500);
  try{
    const r=await api('generate',req);
    if(id!==requestId)return;
    if(revision!==uid){
      if(r.clip){const alt=structuredClone(req.project);alt.clips.push(r.clip);download(new Blob([JSON.stringify(alt)],{type:'application/json'}),'MotionWeave-generated.mw.json')}
      else download(new Blob([JSON.stringify(r.project)],{type:'application/json'}),'MotionWeave-generated.mw.json');
      return showResult('生成时工程有变更，已另存生成结果，未覆盖当前工作。')
    }
    if(r.project)await loadProject(r.project);
    if(r.clip){
      pause();modify(()=>{p.clips.push(r.clip);clipId=r.clip.name;time=0;mode='animate'},true);
      changeClip(r.clip.name,true)
    }
    showResult(r.summary+' · '+r.info.model+' · '+r.info.elapsed+' s'+(r.warnings?.length?'　'+r.warnings.join('，'):''),!!r.warnings?.length)
  }catch(e){showResult(e.message,true)}
  finally{busy=false;clearInterval(timer);$('generate').classList.remove('busy');qsa('[data-ai],[data-design]').forEach(el=>el.disabled=false);updatePanel()}
}
act('generate',generate);
act('help',()=>{
  modal('使用 MotionWeave',
    '<p><strong>01　从一个角色开始</strong><br>选择样例，或导入工程、PNG、PSD、Spine 4.2 ZIP。多张 PNG 使用同一画布并按从后往前的顺序选择。PSD 请先栅格化特效。单张原画可在“拆图”中指定发送给 Codex。</p>'+
    '<p><strong>02　生成并编辑</strong><br>编排动作用于组合基础动作。写关键帧由模型直接设计关节数值。“做角色”可以让模型绘制原创轮廓、绑定和动画，也能选用信使套件。选择片段旁的加号也能离线使用基础动作。</p>'+
    '<p><strong>03　校准</strong><br>绑定模式改初始姿势，属性铅笔改父骨和角色。动画模式拖动部件自动打帧，双击时间轴添加关键帧，拖动菱形改时间。轴心附近拖动为平移，外圈拖动为旋转。双骨 IK 用于等比缩放的手脚关节。</p>'+
    '<p><strong>04　输出</strong><br>保存工程供日后编辑。导出 ZIP 包含 Spine 4.2 区域附件 JSON、图集、Godot 场景与 Unity 导入器。官方二进制、网格变形、约束和曲线轨道不在本版支持范围内。</p>'+
    '<p><strong>快捷键</strong><br>空格 播放　← → 前后帧　K 打帧　Delete 删帧<br>W 平移　E 旋转　P 轴心　I 双骨 IK　B 骨架　O 残影　F 适配<br>Ctrl+S 保存　Ctrl+Z 撤销　Ctrl+Y 重做　Ctrl+Enter 生成</p>',
    [['知道了',()=>{},'primary']],535)
});
window.addEventListener('keydown',e=>{
  if(e.key==='Escape')$('pop').hidden=true;
  if($('dialog').open||!p)return;
  const key=e.key.toLowerCase();
  if((e.ctrlKey||e.metaKey)&&key==='enter'){e.preventDefault();generate().catch(fail);return}
  if((e.ctrlKey||e.metaKey)&&key==='s'){e.preventDefault();save().catch(fail);return}
  if(selectable())return;
  if(e.ctrlKey||e.metaKey){
    if(['z','y'].includes(key)){e.preventDefault();$(key==='z'&&!e.shiftKey?'undo':'redo').click()}
    return
  }
  const commands={' ':'play',b:'toggleBones',o:'onion',g:'toggleGrid',f:'fit',k:'addKey',delete:'removeKey',home:'toStart',end:'toEnd'};
  if(Object.hasOwn(commands,key)){e.preventDefault();$(commands[key]).click()}
  if(key==='arrowleft'||key==='arrowright'){e.preventDefault();seek(time+(key==='arrowleft'?-1:1)/30)}
  if(['w','e','i','p'].includes(key))setTool({w:'move',e:'rotate',i:'ik',p:'pivot'}[key])
});
window.addEventListener('beforeunload',e=>{if((busy||dirty)&&!closing){e.preventDefault();e.returnValue=''}});
window.addEventListener('unhandledrejection',e=>fail(e.reason));
async function boot(){
  config=await api('init',{creative:window.parent!==window});
  for(const k of ['codex','gemini']){
    const value=localStorage.getItem('mw.'+k);if(value)config.models[k]=value
  }
  provider=config.available.codex?'codex':config.available.gemini?'gemini':'local';
  changeAI('motion');
  const old=await draft().catch(()=>null);
  await loadProject(config.project,false);
  if(old){
    $('saveState').textContent='有本机草稿';
    toast('上次的本机草稿可从工程名称菜单恢复。')
  }
  delete config.project;
  const watcher=new ResizeObserver(()=>{if(p)refresh()});
  watcher.observe($('stage'));watcher.observe($('timelineBody'));
  setInterval(()=>api('ping').then(r=>{config.available=r.available}).catch(()=>{if(!closing)showResult('本地服务已断开，请先保存工程，再重启软件。',true)}),30000);
  $('studio').dataset.ready='true'
}
boot().catch(fail);
