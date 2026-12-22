import {icon,icons} from '/icons.js';
import {Player} from '/surface.js';
import {startPlaytest, showGuide} from '/playtest.js';
import {startRoom} from '/art.js';
let room=null,promptOwner=null,level,lastHero='character';
const $=s=>document.getElementById(s),all=(s,el=document)=>Array.from(el.querySelectorAll(s));
const e=x=>String(x).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const token=document.querySelector('meta[name=mw-session]').content;
const clamp=(n,a,b)=>Math.max(a,Math.min(b,n));
const copy=o=>structuredClone(o);
const blank=()=>({meta:null,doc:null,dirty:false,seq:0,undo:[],redo:[]});
const slots={map:blank(),board:blank(),surface:blank(),character:blank()};
const lang={level:'关卡联调',direction:'项目设定',map:'分层地图',character:'骨骼动画',board:'App / 网页',surface:'网格动画'};
const tag={'mw-map-2':'map','mw-surface-1':'surface','mw-board-2':'board','motionweave-1':'character'};
const artLabels={web:'网页首屏',app:'App 引导页',poster:'竖版海报',icon:'应用图标'};
const ideas={
 map:[['夜游古镇','云端古镇，深蓝夜色，蜿蜒溪流和跨河木桥，松树、紫色花树、古塔与暖色灯笼。'],['雪地风车','做一座冬日小岛，湖面上有木桥，林中有风车、宝箱、路牌和稀疏松林。'],['樱花庭院','春日樱花庭院，曲径、溪水、木屋和小灯笼，地势平缓。']],
 board:[['旅行应用','给夜游古镇的手机 App 做一张邀请页，主色为深靛蓝，强调沿途收集灯火。'],['网站主视觉','设计一页夏日山野旅行网站的首屏，留白、青绿色主调，文案简洁自然。'],['秋日海报','红枫旅行主题的秋季招募海报，强调风车、石桥和小径，暖杏橘色。']]
};
const hints={map:ideas.map[0][1],board:ideas.board[0][1]};
const promptBook=new WeakMap();
let kind='map',cfg,cursor,uiSeq=0,busy=false,modalBusy=false,notifyId=0,loaderSeq=0,actorReady=false;
let surfacePlaying=false,surfaceTime=0,surfaceMode='all',lab=null,drivers=[],loadTask=0,actorSeq=0,remoteMode=false,scale=1,artView='web';
let mapData,palette,paletteCache={},tool='select',material='grass',decoration='pine',layer='props',target=null,hover=null,activeCell=null;
let moving=false,travel=false,grid=false,showPath=false,showBlocks=false,walkPercent=0,deltaX=0,deltaY=0,camx=0,camy=0,mapScale=1,drag=null,mapClock=0;
let aiProvider='codex',pendingMessage='',tint=null;
const messages=new Map();
const active=()=>slots[kind],doc=()=>active().doc;
icons();
async function api(name,body={},binary=false){
  const res=await fetch('/kit/'+name,{method:'POST',headers:{'Content-Type':'application/json','X-MotionWeave':token},body:JSON.stringify(body)});
  if(!res.ok){let problem;try{problem=(await res.json()).error}catch{}throw Error(problem||'工作台未响应，检查本地服务')}
  return binary?res.blob():res.json()
}
function note(text,warn=false){
  const el=$('toast');el.textContent=text;el.hidden=false;el.classList.toggle('bad',warn);
  clearTimeout(notifyId);notifyId=setTimeout(()=>el.hidden=true,warn?6000:3300)
}
function fail(err){
  const msg=err?.message||String(err);
  if($('overlay').open&&$('problem'))$('problem').textContent=msg;
  else note(msg,true)
}
const task=fn=>async ev=>{try{await fn(ev)}catch(err){fail(err)}};
const on=(id,fn)=>$(id).addEventListener('click',task(fn));
const unit=(title,body,extra='')=>'<section class="section"><div class="heading"><h2>'+title+'</h2><div class="fill"></div>'+extra+'</div>'+body+'</section>';
const pad=html=>'<div class="pad">'+html+'</div>';
const btn=(id,label,ico='',cl='',tip='')=>'<button id="'+id+'" class="'+cl+'" title="'+e(tip||label)+'">'+(ico?icon(ico):'')+e(label)+'</button>';
const mini=(id,ico,title,yes=false)=>'<button id="'+id+'" data-i="'+ico+'" class="'+(yes?'on':'')+'" title="'+title+'">'+icon(ico)+'</button>';
const options=(pairs,v)=>pairs.map(([key,title])=>'<option value="'+e(key)+'" '+(v===key?'selected':'')+'>'+e(title)+'</option>').join('');
const field=(label,id,v,type='text',attrs='')=>'<label><span>'+label+'</span><input id="'+id+'" value="'+e(v)+'" type="'+type+'" '+attrs+'></label>';
const select=(label,id,pairs,v)=>'<label><span>'+label+'</span><select id="'+id+'">'+options(pairs,v)+'</select></label>';
const checked=(label,id,yes)=>'<label class="check"><input type="checkbox" id="'+id+'" '+(yes?'checked':'')+'>'+e(label)+'</label>';
const range=(label,id,value,min,max,step)=>'<label><span>'+label+'</span><input type="range" id="'+id+'" min="'+min+'" max="'+max+'" value="'+value+'" step="'+step+'"><output class="num" id="'+id+'N">'+value+'</output></label>';
const decode=async data=>{const im=new Image();im.src='data:image/png;base64,'+data;await im.decode();return im};
function view(){
  const work=active(),m=work.meta,project=doc();
  $('undo').disabled=!work.undo.length;$('redo').disabled=!work.redo.length;
  $('projectLabel').textContent=work.doc?.title||lang[kind];
  $('projectLabel').title=work.doc?.title||'';
  $('status').textContent=(m?m.title+' · v'+m.revision:(project?.title||lang[kind])+' · 临时作品')+(work.dirty?' · 有未保存的修改':'');
  $('zoom').textContent=Math.round(scale*100)+'%';
  $('save').title=m?'保存为版本 '+(m.revision+1):'存入本机作品库';
  if(kind==='map'&&mapData)$('stats').textContent='13 × 13 格　'+project.layers.length+' 层　'+project.objects.length+' 个物件　'+mapData.check.walkable+' 格可走';
  else if(kind==='surface'&&project)$('stats').textContent=project.clip.ids.length+' 骨骼　'+project.clip.times.length+' 关键姿势　'+project.clip.duration.toFixed(2)+' 秒';
  else if(kind==='board')$('stats').textContent=artLabels[artView]+'　'+cfg.boards[artView].join(' × ');
  else $('stats').textContent='角色编辑器'
}
function setBusy(visible,text='正在绘制'){
  $('loading').hidden=!visible;
  $('loading').lastChild.textContent=text
}
function mark(){
  const w=active();w.dirty=true;w.seq++;uiSeq++;view()
}
function before(){
  const w=active();w.undo.push(kind==='surface'?w.doc:copy(w.doc));if(w.undo.length>(kind==='surface'?6:28))w.undo.shift();w.redo=[]
}
function modify(fn,mode='all'){
  before();fn(doc());mark();
  if(mode==='fast')renderOnly().catch(fail);
  else if(mode!=='none')refresh().catch(fail)
}
async function history(src,dst){
  const w=active();
  if(!w[src].length)return;
  w[dst].push(w.doc);w.doc=w[src].pop();target=null;mark();
  await refresh()
}
async function replace(next,meta=null,markDirty=false){
  if(next.format==='mw-level-1'){await level.open(next,meta);return true}
  if(cfg.gameOnly&&(next.format==='mw-board-2'||next.format==='mw-direction-1'&&next.product!=='game'))throw Error('这是扩展工具的工程。请用 studio --all-tools 启动完整模式，原文件未改变。');
  if(next.format==='mw-direction-1'){await room.planFromFile(next,meta);return true}
  const tab=tag[next.format];if(!tab)throw Error('未知作品格式');
  const prev=slots[tab];
  if(prev.dirty&&!remoteMode){
    if(!confirm('该工作区有未保存修改。是否把修改另存到作品库，再打开所选内容？取消将留在原稿。'))return false;
    const original=tab==='character'?(await actor('get')).doc:prev.doc;
    if(!original)throw Error('未读取到原稿，请先手动保存');
    await api('save',{doc:original})
  }
  const w=blank();w.meta=meta;w.doc=next;w.dirty=markDirty;
  if(prev.doc&&!meta&&tab!=='character'&&tab!=='surface')w.undo=[prev.doc];
  slots[tab]=w;uiSeq++;
  if(tab==='board')artView='web';
  if(tab==='map'){target=null;layer='props';tool='select';activeCell=null;mapData=null;moving=false;travel=false}
  if(tab==='surface'){surfaceTime=0;surfacePlaying=false;lab=null;surfaceMode='all'}
  await switchTo(tab,true);
  if(tab==='character'){
    await actor('load',{doc:next});w.dirty=false
  }
  return true
}
async function switchTo(tab,force=false){
  if(tab==='board'&&cfg.gameOnly)throw Error('当前为游戏模式');
  if(tab==='surface'||tab==='character')lastHero=tab;
  if(tab===kind&&!force)return;
  if(kind==='character'&&tab!=='character'&&actorReady)await actor('stop');
  if((kind==='map'||kind==='board')&&promptOwner)promptBook.set(promptOwner,$('prompt').value);
  kind=tab;scale=1;camx=0;camy=0;deltaX=deltaY=0;moving=travel=false;surfacePlaying=false;
  loaderSeq++;
  all('[data-space]').forEach(b=>b.classList.toggle('on',b.dataset.space===kind));
  setBusy(false);
  $('workspace').hidden=tab==='character';$('actor').hidden=tab!=='character';
  if(tab==='character'){
    if(!$('actor').hasAttribute('src'))$('actor').src='/animator';
    view();return
  }
  if(tab==='surface'&&!doc()){
    const initial=await api('sample',{kind:'surface'});slots.surface.doc=initial.doc
  }
  if(kind!==tab)return;
  $('world').hidden=kind!=='map';$('design').hidden=kind!=='board';$('comparison').hidden=kind!=='surface';
  $('promptBox').hidden=kind==='surface';
  if(!$('promptBox').hidden){
    promptOwner=doc();
    const init=doc().brief?(kind==='board'?'围绕「'+doc().brand+'」，'+doc().brief.use+'。保留已选主视觉，重写两行标题。':doc().brief.subject+'。'+doc().brief.use+'。'):hints[kind];
    $('prompt').value=promptBook.get(doc())??init;$('ideas').innerHTML='';
    for(const [title,value] of ideas[kind]){
      const b=document.createElement('button');b.textContent=title;b.onclick=()=>{$('prompt').value=value};$('ideas').append(b)
    }
    $('generate').querySelector('span').textContent=doc().brief?(kind==='map'?'场景美术 · 去出稿':'界面设计 · 去改稿'):(kind==='map'?'生成新地图':'生成画板方案');
    $('feedback').textContent=kind==='map'?'模型决定场景和布置，本地检查从起点到终点的路径。':'只发送文字描述，保留已选主视觉。';
    $('feedback').className='';
    if(doc().brief)$('feedback').textContent='进入对应岗位核对要求，生成后保留原稿供比较。'
  }
  await refresh()
}
async function refresh(){
  if(kind==='character'){view();return}
  const y=$('leftContent').scrollTop,r=$('right').scrollTop;
  if(kind==='map'){mapControls();mapSide();mapInspect()}
  if(kind==='board')boardControls();
  if(kind==='surface')surfaceControls();
  $('leftContent').scrollTop=y;$('right').scrollTop=r;
  view();await renderOnly()
}
async function renderOnly(){
  const id=++loaderSeq,state=kind,rev=uiSeq;
  if(!doc())return;
  setBusy(true,kind==='surface'?'正在载入网格':'正在绘制');
  try{
    if(kind==='map'){
      const theme=doc().theme,cacheKey=theme+'_'+JSON.stringify([doc().brief?.medium,doc().brief?.colors]);
      const [data,set]=await Promise.all([api('scene',{doc:doc()}),paletteCache[cacheKey]||api('palette',{theme,brief:doc().brief})]);
      if(id!==loaderSeq||state!==kind||rev!==uiSeq)return;
      if(Object.keys(paletteCache).length>12)paletteCache={};
      paletteCache[cacheKey]=set;palette=set;
      const assets=new Map();
      await Promise.all(Object.entries(data.art).map(async ([k,v])=>assets.set(k,await decode(v))));
      if(!set.im)set.im=await decode(set.actor);
      if(id!==loaderSeq||state!==kind)return;
      const scroll=$('leftContent').scrollTop;
      data.assets=assets;delete data.art;mapData=data;
      mapSide();$('leftContent').scrollTop=scroll;mapInspect();drawMap()
    }else if(kind==='board'){
      const data=await api('board',{doc:doc(),layout:artView});
      if(id!==loaderSeq)return;
      $('poster').src='data:image/png;base64,'+data.image;
      $('poster').style.transform='scale('+scale+')'
    }else if(kind==='surface'){
      await setupSurfaces(id)
    }
    view()
  }finally{if(id===loaderSeq)setBusy(false)}
}
function mapControls(){
  $('localTools').innerHTML=['select','pan','grid','path','blocks'].map((v,i)=>mini('mode'+v,['pointer','move','grid','ik','layer'][i],
    ['选择并拖动物件','平移画布','显示网格','预览可走路线','显示碰撞'][i],[tool==='select',tool==='pan',grid,showPath,showBlocks][i])).join('');
  on('modeselect',()=>pickTool('select'));on('modepan',()=>pickTool('pan'));
  on('modegrid',()=>{grid=!grid;mapControls();drawMap()});
  on('modepath',()=>{showPath=!showPath;mapControls();drawMap()});
  on('modeblocks',()=>{showBlocks=!showBlocks;mapControls();drawMap()});
  $('transport').innerHTML=btn('panPlay',moving?'停止视差':'视差预览',moving?'pause':'play',moving?'on':'secondary')+
    '<input type="range" min="-90" max="90" class="wideControl" aria-label="横向镜头" id="lookX" value="'+deltaX+'">'+
    '<output id="panValue">'+Math.round(deltaX)+' px</output><span class="fill"></span>'+
    btn('travel',cfg.gameOnly?'带角色试走':travel?'停止试走':'角色试走',travel?'pause':'move',travel?'on':'')+
    (cfg.gameOnly?'':btn('toBoard','转到画板','send','secondary'));
  on('panPlay',()=>{moving=!moving;mapControls();drawMap()});
  $('lookX').oninput=()=>{moving=false;deltaX=Number($('lookX').value);deltaY=0;$('panValue').textContent=deltaX+' px';$('panPlay').innerHTML=icon('play')+'视差预览';drawMap()};
  on('travel',()=>{
    if(cfg.gameOnly)return launchLevel();
    if(!mapData?.check.path.length)return note('当前路线不可用，请先连通起点和终点',true);
    travel=!travel;walkPercent=0;mapControls();drawMap()
  });if($('toBoard'))on('toBoard',convert)
}
function mapSide(){
  const s=doc();if(!s)return;
  const colors={grass:'#8ebc69',water:'#45aabd',path:'#e8b571',stone:'#8997a6',bridge:'#b67b4c',void:'#33394b'};
  const tileButtons=Object.entries(cfg.tiles).map(([k,title])=>'<button class="tile '+(tool==='tile'&&material===k?'on':'')+'" data-brush="'+k+'"><span class="block" style="background:'+colors[k]+'"></span>'+title+'</button>').join('');
  const custom=Object.keys(s.textures).filter(k=>!s.layers.some(l=>l.texture===k));
  const names=Object.fromEntries(custom.map((k,n)=>[k,'自定义 '+(n+1)]));
  const props=Object.entries({...cfg.props,...names}).map(([k,n])=>'<button data-piece="'+k+'" title="选中后点击格子放置" class="tile '+(tool==='prop'&&decoration===k?'on':'')+'">'+
    ((s.textures[k]||palette?.icons[k])?'<img alt="" src="data:image/png;base64,'+(s.textures[k]||palette.icons[k])+'">':'<span class="block"></span>')+n+'</button>').join('');
  const layers=[...s.layers].reverse().map(l=>'<div class="layer '+(l.id===layer?'on ':'')+(l.visible?'':'off')+'" data-layer="'+e(l.id)+'">'+
    '<button title="显示或隐藏" data-visible="'+e(l.id)+'">'+icon(l.visible?'eye':'minus',14)+'</button><span>'+e(l.label)+'</span><small>'+l.depth.toFixed(2)+'×</small></div>').join('');
  $('leftContent').innerHTML=unit('叠层 <span>'+s.layers.length+'</span>','<div class="layers">'+layers+'</div>',mini('addPlate','plus','添加独立图片层'))+
    unit('地形笔刷','<div class="tileBar">'+[['raise','抬高'],['lower','降低'],['spawn','起点'],['exit','终点']].map(([k,t])=>'<button class="'+(tool===k?'on':'')+'" data-cmd="'+k+'">'+t+'</button>').join('')+'</div><div class="tiles">'+tileButtons+'</div>')+
    unit('场景物件 <span>'+s.objects.length+'</span>','<div class="tiles">'+props+'</div>',mini('importProp','plus','导入可重复摆放的 PNG 物件'));
  on('addPlate',()=>pickBitmap(false));on('importProp',()=>pickBitmap(true));
  all('[data-layer]').forEach(el=>el.onclick=ev=>{
    if(ev.target.closest('[data-visible]'))return;
    layer=el.dataset.layer;pickTool(layer.startsWith('plate')?'plate':'select')
  });
  all('[data-visible]').forEach(el=>el.onclick=()=>modify(s=>{const l=s.layers.find(v=>v.id===el.dataset.visible);l.visible=!l.visible}));
  all('[data-cmd]').forEach(el=>el.onclick=()=>pickTool(el.dataset.cmd));
  all('[data-brush]').forEach(el=>el.onclick=()=>{material=el.dataset.brush;pickTool('tile')});
  all('[data-piece]').forEach(el=>el.onclick=()=>{decoration=el.dataset.piece;pickTool('prop')})
}
function pickTool(k){
  target=null;tool=k;
  if(['tile','raise','lower','spawn','exit','prop'].includes(k))grid=true;
  mapControls();mapSide();mapInspect();drawMap()
}
function mapInspect(){
  const s=doc(),obj=s.objects.find(o=>o.id===target),l=s.layers.find(l=>l.id===layer)||s.layers[0];
  const check=mapData?.check;
  const status=check?'<div class="hint '+(check.ok?'':'bad')+'">'+icon(check.ok?'ok':'info')+e(check.ok?'已连通 · 推荐路线 '+check.path.length+' 格':check.issues.join('，'))+'</div>':'';
  const idx=s.layers.indexOf(l);
  const tools=['tile','raise','lower','spawn','exit','prop'].includes(tool);
  const control=tools?({tile:'绘制'+cfg.tiles[material],raise:'按格抬高',lower:'按格降低',prop:'放置'+(cfg.props[decoration]||'自定义物件'),spawn:'设置起点',exit:'设置终点'})[tool]:'选择与移动';
  let detail,heading;
  if(obj){
    heading=cfg.props[obj.kind]||'物件';
    detail=range('大小','scaleObject',obj.scale,.25,3,.05)+
        '<div class="row">'+field('X','ox',obj.dx,'number')+field('Y','oy',obj.dy,'number')+'</div>'+
        checked('阻挡所在格','solid',obj.solid)+'<div class="row">'+btn('cloneProp','复制','copy')+btn('remProp','移除','trash')+'</div>';
  }else{
    heading=l.label;
    detail=range('不透明度','alpha',l.alpha,0,1,.05)+
      (['land','props'].includes(l.id)?'<p>与地面碰撞同步，视差倍率固定为 1。</p>':range('视差倍率','depth',l.depth,0,2.5,.01))+
      (l.texture?range('图片缩放','plateScale',l.scale,.05,5,.05):'')+
      '<div class="row">'+btn('moveUp','上移','up')+btn('moveDown','下移','arrow')+(l.texture?btn('dropLayer','移除','trash'):'')+'</div>'
  }
  const scroll=$('right').scrollTop;
  $('inspector').innerHTML=unit('地图与通行',pad(status+select('主题','theme',Object.entries(cfg.themes),s.theme)+
    '<div class="row">'+btn('newMap','套用预设','grid')+btn('addArt','叠入图片','plus')+'</div>'+
    '<p class="fine">'+e(control)+' · 拖拽笔刷可连续绘制。右键或 Esc 返回选择。</p>'))+
    unit(e(heading),pad(detail),'<span class="num">'+(obj?'['+obj.i+','+obj.j+']':e(l.id))+'</span>');
  $('right').scrollTop=scroll;
  $('theme').onchange=()=>modify(s=>s.theme=$('theme').value);
  on('newMap',()=>sampleMenu('newMap','map'));on('addArt',pickBitmap);
  if(obj){
    bindRange('scaleObject',v=>obj.scale=v);
    for(let [id,k] of [['ox','dx'],['oy','dy']])$(id).onchange=()=>modify(()=>obj[k]=clamp(Number($(id).value)||0,-300,300));
    $('solid').onchange=()=>modify(()=>obj.solid=$('solid').checked);
    on('remProp',deleteProp);
    on('cloneProp',()=>{
      if(s.objects.length>=180)throw Error('物件上限为 180');
      const newObj={...obj,id:makeId(),i:Math.min(12,obj.i+1)};
      modify(s=>{s.objects.push(newObj);target=newObj.id})
    })
  }else{
    bindRange('alpha',v=>l.alpha=v,true);
    if($('depth'))bindRange('depth',v=>l.depth=v,true);
    if(l.texture)bindRange('plateScale',v=>l.scale=v);
    for(const [id,n] of [['moveUp',1],['moveDown',-1]]){
      $(id).disabled=idx+n<0||idx+n>=s.layers.length;
      on(id,()=>modify(s=>{s.layers.splice(idx,1);s.layers.splice(idx+n,0,l)}))
    }
    if(l.texture)on('dropLayer',()=>modify(s=>{s.layers.splice(idx,1);delete s.textures[l.texture];layer='props';tool='select'}))
  }
}
function bindRange(id,apply,live=false){
  const el=$(id);let touched=false;
  el.oninput=()=>{
    if(!touched){before();touched=true}
    $(id+'N').textContent=el.value;apply(Number(el.value));
    if(live)drawMap()
  };
  el.onchange=()=>{if(!touched){before();apply(Number(el.value))}touched=false;mark();if(live){mapSide();drawMap()}else renderOnly().catch(fail)}
}
function deleteProp(){
  if(target)modify(s=>{s.objects=s.objects.filter(o=>o.id!==target);target=null})
}
const makeId=()=>('item'+crypto.randomUUID().replaceAll('-','').slice(0,12));

function at(i,j){
  const tile=slots.map.doc.tiles[j*13+i];
  return {x:640+(i-j)*40,y:205+(i+j)*20-tile.z*17}
}
function polygon(ctx,pt,fill,edge,width=1){
  ctx.beginPath();ctx.moveTo(pt.x,pt.y-20);ctx.lineTo(pt.x+40,pt.y);ctx.lineTo(pt.x,pt.y+20);ctx.lineTo(pt.x-40,pt.y);ctx.closePath();
  ctx.fillStyle=fill;ctx.fill();ctx.lineWidth=width;ctx.strokeStyle=edge;ctx.stroke()
}
function drawMap(){
  if(kind!=='map'||!mapData||!doc())return;
  const cv=$('world'),s=doc(),w=cv.clientWidth,h=cv.clientHeight;
  if(w<30||h<30)return;
  const dpr=Math.min(2,devicePixelRatio||1);
  if(cv.width!==Math.round(w*dpr)||cv.height!==Math.round(h*dpr)){cv.width=Math.round(w*dpr);cv.height=Math.round(h*dpr)}
  const ctx=cv.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,w,h);
  mapScale=Math.min((w-32)/1280,(h-32)/820)*scale;
  ctx.save();ctx.translate(w/2+camx,h/2+camy);ctx.scale(mapScale,mapScale);ctx.translate(-640,-410);
  ctx.beginPath();ctx.rect(0,0,1280,820);ctx.clip();
  let route=mapData.check.path,walker=null;
  if(travel&&route.length>=2){
    const step=(walkPercent%1)*(route.length-1),i=Math.floor(step),u=step-i,a=at(...route[i]),b=at(...route[i+1]);
    walker={x:a.x+(b.x-a.x)*u,y:a.y+(b.y-a.y)*u}
  }
  function drawActor(){
    if(!walker||!palette?.im)return;
    const {x,y}=walker;ctx.globalAlpha=1;
    ctx.fillStyle='#18343364';ctx.beginPath();ctx.ellipse(x,y+1,23,10,0,0,Math.PI*2);ctx.fill();
    ctx.drawImage(palette.im,x-48,y-90-4*Math.abs(Math.sin(walkPercent*105)),96,96);walker=null
  }
  for(let l of s.layers){
    if(!l.visible)continue;
    ctx.save();ctx.translate(-deltaX*l.depth,-deltaY*l.depth);
    for(const sp of mapData.pictures){
      if(sp.layer!==l.id)continue;
      if(walker&&l.id==='props'&&sp.id!=='_shade'&&(sp.base>walker.y||sp.id==='_lights'))drawActor();
      ctx.globalAlpha=l.alpha;
      let x=sp.x,y=sp.y;
      if(drag&&drag.sprite===sp.id){x+=drag.dx||0;y+=drag.dy||0}
      ctx.drawImage(mapData.assets.get(sp.key),x,y,sp.w,sp.h);
      if((sp.id===target||tool==='plate'&&sp.id==='_'+layer)&&!moving){
        ctx.save();ctx.lineWidth=1.5/mapScale;ctx.setLineDash([6,5]);ctx.strokeStyle='#f8f7ff';ctx.strokeRect(x,y,sp.w,sp.h);ctx.restore()
      }
    }
    ctx.globalAlpha=1;
    if(l.id==='land'){
      if(grid){
        for(let j=0;j<13;j++)for(let i=0;i<13;i++){
          const t=s.tiles[j*13+i];
          polygon(ctx,at(i,j),t.kind==='void'?'#8381ee15':'#0000','#d4eaff5b',.8/mapScale)
        }
      }
      if(showBlocks)for(const pos of mapData.check.blocked)polygon(ctx,at(...pos),'#ff666144','#ffa896ad',1.2);
      if((showPath||travel)&&route.length){
        ctx.beginPath();
        route.forEach((q,i)=>{const pt=at(...q);i?ctx.lineTo(pt.x,pt.y):ctx.moveTo(pt.x,pt.y)});
        ctx.strokeStyle='#18303ca8';ctx.lineWidth=8;ctx.stroke();
        ctx.setLineDash([6,8]);ctx.strokeStyle='#fff8bb';ctx.lineWidth=3;ctx.stroke();ctx.setLineDash([])
      }
      if(showPath||grid||travel)for(const [xy,c,symbol] of [[s.spawn,'#76ffce','起'],[s.exit,'#ffda81','终']]){
        const z=at(...xy);ctx.fillStyle='#162038';ctx.strokeStyle=c;ctx.lineWidth=3;ctx.beginPath();ctx.arc(z.x,z.y,15,0,Math.PI*2);ctx.fill();ctx.stroke();
        ctx.fillStyle=c;ctx.font='bold 15px "Microsoft YaHei UI"';ctx.textAlign='center';ctx.fillText(symbol,z.x,z.y+5)
      }
    }
    if(l.id==='props')drawActor();
    ctx.restore()
  }
  ctx.translate(-deltaX,-deltaY);
  if(hover&&tool!=='pan'&&!moving){
    polygon(ctx,at(hover.i,hover.j),'#ecfff133','#a2ffe2',1.65/mapScale);
  }
  if(drag?.visited)for(let k of drag.visited)polygon(ctx,at(k%13,Math.floor(k/13)),'#a7ffcb69','#cef6ed',1.4);
  ctx.restore()
}
function pointer(ev){
  const cv=$('world'),rect=cv.getBoundingClientRect();
  return {x:(ev.clientX-rect.left-rect.width/2-camx)/mapScale+640,y:(ev.clientY-rect.top-rect.height/2-camy)/mapScale+410}
}
function cellFrom(p){
  const dx=p.x+deltaX,dy=p.y+deltaY;
  let found,rank=-Infinity;
  for(let j=0;j<13;j++)for(let i=0;i<13;i++){
    const pt=at(i,j),dist=Math.abs(pt.x-dx)/40+Math.abs(pt.y-dy)/20;
    const w=doc().tiles[j*13+i].kind==='void'?-30:0;
    if(dist<=1.04&&i+j+w>rank){found={i,j};rank=i+j+w}
  }
  return found
}
function brush(q){
  if(!q||!drag?.visited)return;
  const idx=q.j*13+q.i;
  if(drag.visited.has(idx))return;
  const s=doc();
  if(tool==='prop'&&s.objects.length>=180)return note('物件已满',true);
  if(!drag.changed){before();drag.changed=true}
  drag.visited.add(idx);
  if(tool==='tile')s.tiles[idx].kind=material;
  if(tool==='raise'||tool==='lower')s.tiles[idx].z=clamp(s.tiles[idx].z+(tool==='raise'?1:-1),0,5);
  if(tool==='spawn'||tool==='exit')s[tool]=[q.i,q.j];
  if(tool==='prop'){
    const id=makeId();s.objects.push({id,kind:decoration,i:q.i,j:q.j,dx:0,dy:0,scale:1,solid:cfg.solid.includes(decoration)});target=id
  }
  drawMap()
}
$('world').oncontextmenu=ev=>{ev.preventDefault();pickTool('select')};
$('world').onpointerdown=ev=>{
  if(ev.button===2||!mapData||busy)return;
  const p=pointer(ev),cell=cellFrom(p);hover=cell;
  const cv=$('world');cv.setPointerCapture(ev.pointerId);
  moving=false;mapControls();
  drag={x:ev.clientX,y:ev.clientY,origX:camx,origY:camy};
  if(tool==='pan'||ev.button===1||ev.altKey){drag.pan=true;return}
  if(tool==='plate'){
    drag.sprite='_'+layer;drag.plate=true;return
  }
  if(tool==='select'){
    const item=[...mapData.pictures].reverse().find(o=>o.layer==='props'&&!o.id.startsWith('_')&&
      p.x+deltaX>=o.x&&p.x+deltaX<=o.x+o.w&&p.y+deltaY>=o.y&&p.y+deltaY<=o.y+o.h);
    target=item?.id;activeCell=cell;drag.sprite=target;
    if(!item)drag.pan=true;else layer='props';
    mapSide();mapInspect();drawMap();return
  }
  drag.visited=new Set();brush(cell)
};
$('world').onpointermove=ev=>{
  if(!mapData||kind!=='map')return;
  const p=pointer(ev);hover=cellFrom(p);
  if(drag){
    let dx=ev.clientX-drag.x,dy=ev.clientY-drag.y;
    if(drag.pan){camx=drag.origX+dx;camy=drag.origY+dy}
    else if(drag.visited)brush(hover);
    else if(drag.sprite){drag.dx=dx/mapScale;drag.dy=dy/mapScale}
  }
  drawMap()
};
function drop(){
  if(!drag)return;
  const d=drag;drag=null;
  if(d.changed){mark();refresh().catch(fail)}
  else if(d.sprite&&Math.hypot(d.dx||0,d.dy||0)>2){
    if(d.plate)modify(s=>{const l=s.layers.find(v=>v.id===layer);l.x=clamp(Math.round(l.x+d.dx),-1280,2560);l.y=clamp(Math.round(l.y+d.dy),-820,1640)});
    else if(hover)modify(s=>{const o=s.objects.find(t=>t.id===d.sprite);o.i=hover.i;o.j=hover.j;o.dx=o.dy=0});
    else drawMap()
  }else drawMap()
}
$('world').onlostpointercapture=drop;
$('world').onpointercancel=drop;
$('world').onpointerleave=()=>{if(!drag){hover=null;drawMap()}};
$('stage').addEventListener('wheel',ev=>{
  if(ev.ctrlKey)return;
  ev.preventDefault();zoom(scale*Math.exp(clamp(-ev.deltaY*.001,-.35,.35)))
},{passive:false});
function zoom(v){
  scale=clamp(v,.3,3.3);view();
  if(kind==='map')drawMap();
  if(kind==='board')$('poster').style.transform='scale('+scale+')';
  if(kind==='surface')$('comparison').style.transform='scale('+scale+')'
}
function fitView(){camx=camy=0;zoom(1)}

function boardControls(){
  const b=doc();
  $('localTools').innerHTML='<div class="switch">'+Object.keys(artLabels).map(k=>'<button data-layout="'+k+'" class="'+(artView===k?'on':'')+'">'+({web:'网页',app:'App',poster:'海报',icon:'图标'})[k]+'</button>').join('')+'</div>';
  const forms=Object.entries(artLabels).map(([k,v])=>'<button class="'+(k===artView?'on':'')+'" data-layout="'+k+'">'+icon('image',14)+e(v)+'<span class="fill"></span><small>'+cfg.boards[k].join('×')+'</small></button>').join('');
  const palettes=b.brief?'<button id="paletteGuide"><div class="swatches">'+b.brief.colors.map(k=>'<span style="background:'+e(k)+'"></span>').join('')+'</div>项目色板</button>'+btn('compareNew','比较三种构图','layer'):Object.entries(cfg.palettes).map(([k,colors])=>'<button data-palette="'+k+'" class="'+(b.palette===k?'on':'')+'">'+
    '<div class="swatches">'+colors.map(c=>'<span style="background:'+c+'"></span>').join('')+'</div>'+({lake:'松石',plum:'月夜',blue:'晴蓝',apricot:'暖橙',mono:'墨色'})[k]+'</button>').join('');
  $('leftContent').innerHTML=unit('导出画幅','<div class="list">'+forms+'</div>')+unit('配色方案','<div class="list">'+palettes+'</div>')+
    unit('主视觉',pad(select('素材','sceneAsset',[...((b.image||b.illustration||b.drawing)?[['attached','当前独立主图']]:[]),...Object.entries(cfg.themes)],(b.image||b.illustration||b.drawing)?'attached':b.subject)+btn('replaceArt','使用自己的图片','image','wide secondary')+btn('makeArt','绘制矢量主图','spark','primary wide')+btn('focusExample','打开计时 App 样例','grid','wide')+
      ((b.image||b.illustration||b.drawing)?btn('clearArt','恢复主题素材','undo','wide'):'')+'<p class="fine">也可以在地图或角色里选“转到画板”，直接使用当前作品。</p>'));
  const dropImage=b=>{delete b.image;delete b.illustration;delete b.drawing;delete b.iconLayers;delete b.origin;delete b.sourcePose;delete b.placeholder};
  $('sceneAsset').onchange=()=>{if($('sceneAsset').value!=='attached')modify(b=>{b.subject=$('sceneAsset').value;dropImage(b)})};
  const locked=b.brief?.locks??[];
  for(const id of ['sceneAsset','makeArt','replaceArt','clearArt'])if($(id))$(id).disabled=locked.includes('art');
  if(b.brief){
    on('paletteGuide',async()=>{await room.open('director',artView);room.settings('style')});
    on('compareNew',async()=>{await room.open('interface',artView);await room.variants()})
  }
  on('replaceArt',pickBitmap);
  if($('clearArt'))on('clearArt',()=>modify(dropImage));
  on('makeArt',()=>b.brief?room.open('illustrator',artView):makeIllustration());$('makeArt').style.marginTop='9px';
  on('focusExample',async()=>replace((await api('art-sample',{key:'focus'})).doc));
  all('[data-layout]').forEach(el=>el.onclick=()=>{artView=el.dataset.layout;fitView();refresh().catch(fail)});
  all('[data-palette]').forEach(el=>el.onclick=()=>modify(b=>b.palette=el.dataset.palette));
  $('inspector').innerHTML=unit('排版与文案',pad((b.brief?select('构图','composition',Object.entries(cfg.catalog.layouts),b.composition)+select('点击后','action',Object.entries(cfg.catalog.buttons),b.action)+(b.action==='timer'?field('分钟数','minutes',b.minutes,'number','min="1" max="90" step="1"'):''):select('构图','layout',[['split','图文分栏'],['centered','居中构图']],b.layout))+
    [['brand','品牌',18],['overline','眉题',36],['title1','标题上行',22],['title2','标题下行',22],['button','按钮文字',16]].map(([k,n,m])=>field(n,k,b[k],'text','maxlength="'+m+'"')).join('')+
    '<label><span>说明文字</span><textarea id="description" maxlength="100">'+e(b.description)+'</textarea></label>'+
    range('主图缩放','heroScale',b.scale,.45,1.5,.05)));
  if(b.brief){
    $('composition').disabled=locked.includes('composition');
    $('action').disabled=locked.includes('composition');
    $('heroScale').disabled=locked.includes('composition');
    $('composition').onchange=()=>modify(v=>{v.composition=$('composition').value});
    $('action').onchange=()=>modify(v=>{
      v.action=$('action').value;
      if(!locked.includes('words')&&v.action!=='none')v.button={timer:'开始计时',subject:'查看原画',poster:'查看海报'}[v.action]
    });
    if($('minutes')){
      $('minutes').disabled=locked.includes('composition');
      $('minutes').onchange=()=>modify(v=>v.minutes=clamp(Math.round(Number($('minutes').value)||25),1,90))
    }
    if(b.drawing){
      const items=b.drawing.layers.map(v=>checked(e(v.label),'ico_'+v.id,!b.iconLayers||b.iconLayers.includes(v.id))).join('');
      $('inspector').insertAdjacentHTML('beforeend',unit('图标独立选层',pad('<p>关掉次要物件，网页与海报仍保留完整主图。</p><div class="pickIcons">'+items+'</div>')));
      for(const row of b.drawing.layers){
        $('ico_'+row.id).disabled=locked.includes('art');
        $('ico_'+row.id).onchange=()=>{
          const layers=b.drawing.layers.filter(v=>$('ico_'+v.id).checked).map(v=>v.id);
          if(!layers.length){$('ico_'+row.id).checked=true;return note('至少保留一个图层',true)}
          artView='icon';modify(v=>v.iconLayers=layers)
        }
      }
    }
  }
  for(let key of ['layout','brand','overline','title1','title2','description','button']){
    if(!$(key))continue;
    $(key).disabled=locked.includes(key==='layout'?'composition':'words')||(key==='button'&&b.action==='none');
    $(key).onchange=()=>{
      const v=$(key).value.trim().replace(/\s+/g,' ');
      if(!v){$(key).value=b[key];return note('请填写文字',true)}
      modify(doc=>doc[key]=v,'fast')
    }
  }
  bindRange('heroScale',n=>b.scale=n);
  $('transport').innerHTML='<span class="fine">四种画幅共用主视觉和文案</span><span class="fill"></span>'+btn('png','当前 PNG','image')+btn('artPack','导出全套','export','secondary');
  on('png',()=>sendFile('png'));on('artPack',()=>sendFile('zip'));
}
function surfaceControls(){
  const p=doc();
  $('localTools').innerHTML=lab?'<div class="switch">'+[["all","同步"],["0","当前"],["1","对照"]].map(([id,k])=>'<button data-compare="'+id+'" class="'+(surfaceMode===id?'on':'')+'">'+k+'</button>').join('')+'</div>':'<span class="muted">网格回放</span>';
  all('[data-compare]').forEach(el=>el.onclick=()=>{surfaceMode=el.dataset.compare;refresh().catch(fail)});
  $('leftContent').innerHTML=unit('网格文件',pad(btn('loadSpine','导入 Spine ZIP','open','wide secondary')+btn('defaultMesh','加载公开样例','grid','wide')+btn('secondMesh','和作品库动作比较','copy','wide')+
    '<p>单页 JSON、atlas 和 PNG。支持 3.8、4.2、4.3 常用轨道子集。</p>'))+
    unit('显示部件 <span>'+Object.keys(p.clip.keys).length+'</span>','<div class="layers">'+Object.keys(p.clip.keys).map((k,i)=>'<div class="layer" data-mute="'+i+'" title="'+e(k)+'">'+icon('eye',14)+'<span>'+e(k.split('/')[0])+'</span></div>').join('')+'</div>');
  on('loadSpine',browse);on('defaultMesh',async()=>replace((await api('sample',{kind:'surface'})).doc));
  all('[data-mute]').forEach(el=>el.onclick=()=>{el.classList.toggle('off');el.querySelector('svg').outerHTML=icon(el.classList.contains('off')?'minus':'eye',14)});
  on('secondMesh',compareSaved);
  const score=lab?.custom?'<p class="ok">轮廓重合度 '+(lab.stats.mean_iou*100).toFixed(2)+'% · '+lab.stats.samples+' 次采样</p><p>最低帧 '+(lab.stats.worst*100).toFixed(2)+'%，前景颜色平均误差 '+lab.stats.mean_rgb_mae.toFixed(2)+' / 255。'+(lab.stats.matched_ids?'同名关节平均偏差 '+lab.stats.joint_px.toFixed(2)+' px。':'骨骼不同，按各自外框适配。')+'编辑和导出作用于当前版。</p>':'<p>烘焙网格保留顶点、颜色、运动和支持的事件。调整只影响当前副本。</p>';
  $('inspector').innerHTML=unit('网格检视',pad((p.setup?btn('newSurface','AI 创作新动作','spark','wide primary'):'')+score+'<p>'+e(p.clip.version)+' · '+p.clip.ids.length+' 根骨骼 · '+p.clip.times.length+' 个姿势</p>'))+
    unit('节奏与表现',pad(field('时长 / 秒','seconds',p.clip.duration,'number','step=".05" min=".1" max="180"')+
      range('幅度倍率','intensity',1,0,2,.05)+checked('循环播放','looping',p.loop)+checked('水平镜像','mirror',false)+
      '<p>点击左侧眼睛可标记需要隐藏的部件，点下方按钮后生效。</p>'+btn('applyMesh','应用到独立副本','ok','primary wide')));
  if($('newSurface'))on('newSurface',directSurface);
  $('intensity').oninput=()=>$('intensityN').textContent=$('intensity').value;
  on('applyMesh',async()=>{
    const muted=all('[data-mute].off').map(el=>Object.keys(p.clip.keys)[Number(el.dataset.mute)]);
    const result=await api('change',{doc:p,changes:{seconds:Number($('seconds').value),loop:$('looping').checked,intensity:Number($('intensity').value),mirror:$('mirror').checked,muted}});
    before();active().doc=result.doc;lab=null;surfacePlaying=false;mark();await refresh()
  });
  $('transport').innerHTML=mini('meshPlay',surfacePlaying?'pause':'play','播放 / 暂停',true)+'<input class="wideControl" aria-label="时间位置" id="meshTime" type="range" min="0" max="1" step=".001" value="'+surfaceTime+'"><output id="timeVal"></output><div class="fill"></div>'+(cfg.gameOnly?btn('meshLevel','放进地图','play','secondary'):btn('meshBoard','转到画板','send','secondary'));
  on('meshPlay',()=>{surfacePlaying=!surfacePlaying;if(surfaceTime>=1)surfaceTime=0;drawMesh()});
  if($('meshBoard'))on('meshBoard',convert);else on('meshLevel',launchLevel);
  $('meshTime').oninput=()=>{surfacePlaying=false;surfaceTime=Number($('meshTime').value);drawMesh()}
}
async function setupSurfaces(id){
  const n=lab&&surfaceMode==='all'?lab.versions.length:1;
  const container=$('comparison');
  container.style.transform='scale('+scale+')';
  if(drivers.length!==n){
    for(let d of drivers)d.gl.getExtension('WEBGL_lose_context')?.loseContext();
    drivers=[];container.innerHTML='';
    for(let k=0;k<n;k++){
      const f=document.createElement('figure');f.innerHTML='<figcaption></figcaption><canvas width="620" height="620"></canvas><small></small>';
      container.append(f);drivers.push(new Player(f.querySelector('canvas')))
    }
  }
  const shown=lab?(n>1?lab.versions.map((v,i)=>i):[Number(surfaceMode)]):[0];
  await Promise.all(drivers.map(async (d,i)=>{
    const p=lab?lab.versions[shown[i]]:doc(),f=d.canvas.parentElement;
    f.querySelector('figcaption').textContent=lab?['当前作品','对照作品'][shown[i]]:p.title;
    f.querySelector('small').textContent=p.clip.duration.toFixed(2)+' 秒 · '+p.clip.frames.length+' 个姿势';
    await d.load(p)
  }));
  if(id===loaderSeq)drawMesh()
}
function drawMesh(){
  if(kind!=='surface'||!doc()||!$('meshTime'))return;
  const t=surfaceTime,d=doc().clip.duration;
  for(let player of drivers)player.draw(t);
  $('meshTime').value=t;$('timeVal').textContent=(d*t).toFixed(2)+' / '+d.toFixed(2)+' s';
  const el=$('meshPlay');
  if(el.dataset.state!==String(surfacePlaying)){
    el.dataset.state=String(surfacePlaying);el.innerHTML=icon(surfacePlaying?'pause':'play')
  }
}

function modal(title,html,actions=[],width=486){
  $('menu').hidden=true;
  const dialog=$('overlay');dialog.style.width=width+'px';$('title').textContent=title;
  $('contents').innerHTML=html+'<p class="bad" id="problem"></p><div class="actions"></div>';
  const row=$('contents').querySelector('.actions');
  for(const [text,cb,style] of actions){
    const b=document.createElement('button');b.textContent=text;b.className=style||'secondary';
    b.onclick=task(async()=>{b.disabled=true;try{if(await cb()!==false)dialog.close()}finally{b.disabled=false}});
    row.append(b)
  }
  if(!dialog.open)dialog.showModal()
}
function popup(anchor,items){
  const where=$(anchor).getBoundingClientRect(),m=$('menu');m.innerHTML='';
  for(const [symbol,title,callback] of items){
    const b=document.createElement('button');b.innerHTML=icon(symbol)+e(title);
    b.onclick=task(async()=>{m.hidden=true;await callback()});m.append(b)
  }
  m.hidden=false;m.style.left=clamp(where.right-m.offsetWidth,5,innerWidth-m.offsetWidth-8)+'px';
  m.style.top=(where.bottom+m.offsetHeight>=innerHeight?Math.max(2,where.top-m.offsetHeight-3):where.bottom+4)+'px'
}
on('close',()=>$('overlay').close());
window.addEventListener('pointerdown',event=>{if(!$('menu').contains(event.target))$('menu').hidden=true});
function sampleMenu(id,space){
  const entries=Object.entries(space==='map'?{blank:'空白地图',...cfg.themes}:{lake:'青屿',plum:'月夜',apricot:'枫信',blue:'见山'});
  popup(id,entries.map(([key,t])=>['layer',t,async()=>replace((await api('sample',{kind:space,key})).doc)]))
}
on('rename',()=>{
  const p=doc();
  modal('工程名称',field('名称','projName',p.title,'text','maxlength="36"')+field('文件标识','projKey',p.name),
    [['应用',()=>{
      let title=$('projName').value.trim(),name=$('projKey').value.trim();
      if(!/^[a-zA-Z][a-zA-Z0-9_-]{0,47}$/.test(name)||!title)throw Error('标识需由英文字母开头，最多 48 个字符');
      modify(d=>{d.title=title;d.name=name})
    },'primary']])
});
async function save(asCopy=false){
  const space=kind,w=active();
  const image=space==='character'?(await actor('get')).doc:w.doc;
  if(!image)return;
  const meta=asCopy?null:w.meta;
  const seq=w.seq;
  const result=await api('save',{doc:image,id:meta?.id,base:meta?.revision});
  w.meta=result;
  if(seq===w.seq){
    w.dirty=false;
    if(space==='character')await actor('saved')
  }
  view();note('已保存到作品库 · '+result.title+' v'+result.revision);
  return result
}
on('save',()=>save(false));
function getData(file){
  if(file.size>49*1024*1024)throw Error('请选择 49 MB 以内的文件');
  return new Promise((ok,no)=>{
    const r=new FileReader();r.onerror=()=>no(Error('文件读取失败'));r.onload=()=>ok(String(r.result).split(',')[1]);r.readAsDataURL(file)
  })
}
function browse(){$('file').value='';$('file').click()}
function pickBitmap(prop=false){$('bitmap').dataset.use=prop===true?'prop':'plate';$('bitmap').value='';$('bitmap').click()}
$('bitmap').onchange=task(async()=>{
  const f=$('bitmap').files[0];if(!f)return;
  const asProp=$('bitmap').dataset.use==='prop';
  const result=await api('bitmap',{doc:doc(),asProp,data:await getData(f),label:f.name.replace(/\.[^.]+$/,'').slice(0,23)||'新图层'});
  before();active().doc=result.doc;mark();
  if(kind==='map'){if(asProp){tool='prop';layer='props';decoration=Object.keys(doc().textures).at(-1);grid=true;target=null}else{layer=doc().layers.at(-1).id;tool='plate'}}
  await refresh()
});
async function importFile(file){
  if(!file)return;
  const data=await getData(file);
  const receive=async options=>{
    setBusy(true,'正在读取和校准');
    try{
      const result=await api('raw',{file:file.name,data,options});
      if(cfg.gameOnly&&(result.doc.format==='mw-board-2'||result.doc.format==='mw-direction-1'&&result.doc.product!=='game'))throw Error('该工程属于扩展工具，请以 studio --all-tools 打开。');
      if(!['mw-direction-1','mw-level-1'].includes(result.doc.format))room.leave();
      if(await replace(result.doc,null,true)){room.toDraft();note('已载入 '+result.doc.title)}
    }finally{setBusy(false)}
  };
  if(/\.zip$/i.test(file.name)){
    let index;
    try{index=await api('raw',{file:file.name,data,list:true})}catch{}
    if(index){
      const canRecover=String(index.version).startsWith('4.2');
      const body='<p>Spine '+e(index.version)+' · '+index.clips.length+' 段动画。导入网格保留选中片段的可见顶点和发光。</p>'+
        (canRecover?'<p>如果包含单皮肤区域附件和独立图片，可选「打开可编辑分件」读取所有片段。只提供图集时请选择网格导入。</p>':'')+
        select('动画片段','clipIndex',index.clips.map(t=>[t,t]),index.clips[0])+
        select('采样密度','meshSamples',[['64','64 · 快速'],['128','128 · 标准'],['256','256 · 精细']],'256')+
        checked('图集为预乘透明度 PMA','pma',index.pma)+checked('循环播放','loop',true);
      modal('选择要导入的动作',body,[...(canRecover?[['打开可编辑分件',async()=>receive({asRig:true})]]:[]),['导入网格',async()=>receive({clip:$('clipIndex').value,samples:Number($('meshSamples').value),pma:$('pma').checked,loop:$('loop').checked}),'primary']]);
      return
    }
  }
  await receive({})
}
$('file').onchange=task(()=>importFile($('file').files[0]));
on('open',()=>{
  if(room?.visible())browse();
  else if(kind==='character')popup('open',[['open','角色工程 / 分层 PNG / PSD',()=>actor('import')],['grid','角色样例',()=>actor('samples')],['folder','地图 / 画板 / 网格工程',browse]]);
  else browse()
});
window.addEventListener('dragover',ev=>{if(ev.dataTransfer.types.includes('Files'))ev.preventDefault()});
window.addEventListener('drop',ev=>{ev.preventDefault();if(!$('overlay').open)importFile(ev.dataTransfer.files[0]).catch(fail)});
function download(blob,name){
  const link=document.createElement('a');link.href=URL.createObjectURL(blob);link.download=name;
  document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(link.href),45000)
}
async function sendFile(format){
  const actual=kind==='character'?await actor('get'):{doc:doc()};
  let source=actual.doc;
  const body={doc:source,format,clip:actual.clip,view:artView,position:actual.position??surfaceTime,x:Math.round(deltaX),y:Math.round(deltaY)};
  if(kind==='map'&&!mapData?.check.ok&&!['png','project'].includes(format)){
    if(!confirm('当前地图有通行或图层警告。仍然导出并保留检查报告吗？'))return
  }
  const ending=({character:'.mw.json',map:'.mwmap.json',board:'.mwboard.json',surface:'.mws.json'})[kind];
  const suffix=format==='project'?ending:format==='png'?(kind==='board'?'-'+artView:'')+'.png':'-'+format+'.zip';
  const name=source.name+suffix;
  setBusy(true,'正在打包');
  try{
    const blob=await api('export',body,true);
    download(blob,name);note('已生成 '+name+'，请查看浏览器下载')
  }finally{setBusy(false)}
}
on('export',()=>{
  let entries=[['save','可编辑工程文件',()=>sendFile('project')],['image','当前画面 PNG',()=>sendFile('png')]];
  if(kind==='character')entries=[['export','Spine 4.2 + Godot + Unity',()=>actor('export')],['clips','当前片段 GIF',()=>actor('gif')],...entries,['send','转到 App / 网页画板',convert]];
  if(kind==='board')entries=[['export','App + 网页 + 海报 + 图标',()=>sendFile('zip')],...entries];
  if(kind==='map'||kind==='surface')entries=[['export','Godot + Unity 完整包',()=>sendFile('both')],['folder','仅 Godot 接入包',()=>sendFile('godot')],['folder','仅 Unity 接入包',()=>sendFile('unity')],...entries];
  entries.unshift(['ok','交付净包 · 不含工程与意见',async()=>{const src=kind==='character'?(await actor('get')).doc:doc();download(await api('art-clean',{doc:src},true),src.name+'-delivery.zip')}]);
  if(cfg.gameOnly)entries=[['play','关卡联调与引擎包',launchLevel],...entries.filter(v=>v[2]!==convert)];
  popup('export',entries)
});
async function convert(){
  const d=kind==='character'?await actor('get'):{doc:doc(),position:surfaceTime};
  d.palette=({night:'plum',snow:'blue',ember:'apricot'})[d.doc.theme]||'lake';
  const converted=await api('convert',d);
  await replace(converted.doc,null,true)
}
on('library',async()=>{
  const projects=(await api('list')).projects.filter(v=>!cfg.gameOnly||v.kind!=='board'&&(v.kind!=='direction'||!v.product||v.product==='game'));
  const cards=projects.map((v,n)=>'<div class="row fileRow" data-id="'+e(v.id)+'"><div class="fill"><b>'+e(v.title)+'</b><br><small>'+e(lang[v.kind])+'　'+e(v.id)+'　'+new Date(v.updated).toLocaleString('zh-CN',{hour12:false,timeZone:'Asia/Shanghai'})+'</small></div><select aria-label="版本">'+options(Array.from({length:Math.min(v.revision,300)},(_,i)=>[String(v.revision-i),'v'+(v.revision-i)]),String(v.revision))+'</select><button class="secondary">打开</button></div>').join('');
  modal('本机作品库','<p>保存时追加版本。打开历史版本会新建副本，原记录仍保留。</p><code>'+e(cfg.workspace)+'</code>'+(cards||'<p>这里还没有作品。点击“保存”记录当前版本。</p>'),
    [['当前作品另存副本',()=>save(true)],['关闭',()=>true,'primary']],730);
  all('.fileRow button').forEach(b=>b.onclick=task(async()=>{
    const row=b.closest('.fileRow'),id=row.dataset.id,revision=Number(row.querySelector('select').value);
    const r=await api('open',{id,revision});$('overlay').close();
    const historical=projects.find(v=>v.id===id).revision!==revision;
    if(!['mw-direction-1','mw-level-1'].includes(r.doc.format))room.leave();
    if(await replace(r.doc,historical?null:r.meta,historical))room.toDraft()
  }))
});
on('modelSettings',()=>{
  modal('模型与隐私','<p>自动化默认使用本地 Qwen3。桌面可使用已登录 Codex 订阅，只发送文字与必要的结构，不自动发送图片。按量计费的 Gemini 入口仅在原骨骼编辑器里单独授权。</p>'+
    field('Codex','modelEdit',cfg.models.codex,'text','maxlength="65"')+'<p>绿色以外的状态由 CLI 自身返回。输入模型 ID 不会切换账号。</p>',
    [['本次使用',()=>{let v=$('modelEdit').value;if(!/^[A-Za-z0-9][A-Za-z0-9_.-]{0,64}$/.test(v))throw Error('模型 ID 无效');cfg.models.codex=v;modelPicker()},'primary']])
});
function modelPicker(){
  $('provider').innerHTML=options(['codex','local'].map(key=>[key,(key==='codex'?'Codex · ':'本地 · ')+cfg.models[key]+(cfg.modelsEnabled[key]?'':' · 未检测到')]),aiProvider)
}
$('provider').onchange=()=>aiProvider=$('provider').value;
on('generate',async()=>{
  if(busy||!['map','board'].includes(kind))return;
  const input=$('prompt').value.trim(),space=kind,current=active(),seq=current.seq;
  if(!input)throw Error('请填写创作说明');
  if(doc().brief){await room.open(kind==='map'?'scene':'interface',artView);if($('jobPrompt'))$('jobPrompt').value=input;return}
  if(!cfg.modelsEnabled[aiProvider])throw Error('未检测到当前模型，请检查安装目录');
  if(aiProvider==='codex'&&!confirm('使用现有 Codex 订阅生成本次方案？只发送输入的文字，不上传本机作品或图片。'))return;
  const send={kind,provider:aiProvider,prompt:input,modelName:cfg.models[aiProvider],confirmCloud:aiProvider==='codex'};
  if(space==='board'&&doc().image)send.image=doc().image;
  if(space==='board'&&doc().illustration)send.illustration=doc().illustration;
  busy=true;$('generate').disabled=true;$('generate').classList.add('busy');
  $('feedback').className='';const start=Date.now();
  const ticker=setInterval(()=>{$('feedback').textContent='正在设计 · '+Math.floor((Date.now()-start)/1000)+' 秒'},400);
  try{
    const result=await api('ai',send);
    clearInterval(ticker);
    if(current!==slots[space]||kind!==space||seq!==current.seq){
      const meta=await api('save',{doc:result.doc});return note('当前作品发生变化，新方案已存入作品库 '+meta.id)
    }
    before();current.doc=result.doc;current.meta=null;mark();
    target=null;tool='select';layer='props';moving=travel=false;camx=camy=deltaX=deltaY=0;mapData=null;
    await refresh();
    $('feedback').className='ok';$('feedback').textContent=result.info.model+' · '+result.info.elapsed+' 秒 · 可撤销'+(result.info.applied&&JSON.stringify(result.info.applied)!==JSON.stringify(result.info.plan)?' · 已核对明确要求与重复项':'')
  }catch(err){clearInterval(ticker);$('feedback').className='bad';$('feedback').textContent=err.message;throw err}
  finally{clearInterval(ticker);busy=false;$('generate').disabled=false;$('generate').classList.remove('busy')}
});
function actor(cmd,data={}){
  return new Promise((ok,no)=>{
    const seq=++actorSeq;
    const send=()=>$('actor').contentWindow.postMessage({cmd,data,seq},location.origin);
    const timer=setTimeout(()=>{messages.delete(seq);no(Error('角色工作台还在载入，请稍后再试'))},20000);
    messages.set(seq,{ok,no,timer,send});
    if(actorReady)send()
  })
}
window.addEventListener('message',event=>{
  if(event.origin!==location.origin||event.source!==$('actor').contentWindow)return;
  const m=event.data;
  if(m.mw==='changed'){
    const w=slots.character;w.dirty=m.dirty;w.seq=m.revision;
    if(!actorReady){actorReady=true;for(let job of messages.values())job.send()}
    if(kind==='character')view()
  }
  if(m.mw==='response'){
    const job=messages.get(m.seq);if(!job)return;
    clearTimeout(job.timer);messages.delete(m.seq);
    m.error?job.no(Error(m.error)):job.ok(m.result)
  }
});
async function obey(event){
  if(busy||$('overlay').open||drag)return 'unsaved';
  if($('playScreen').open)return level.remote(event);
  const item=await api('open',{id:event.id,revision:event.revision});
  const space=item.meta.kind,work=slots[space],action=event.action,q=event.params;
  if(space==='level'){
    if(active().dirty||$('playScreen').open)return 'unsaved';
    if(!['open','play','pause','seek'].includes(action)||action!=='open'&&item.meta.checks.length)return 'rejected';
    await level.open(item.doc,item.meta,q.position??0,action==='play');return 'applied'
  }
  if(!work||cfg.gameOnly&&space==='board')return 'rejected';
  if(work.dirty||active().dirty||busy||$('overlay').open||drag)return 'unsaved';
  if(action==='role'&&!cfg.catalog.jobs[q.role])return 'rejected';
  if(action==='layout'&&space!=='board'||action==='look'&&space!=='map'||action==='seek'&&!['surface','character'].includes(space))return 'rejected';
  if(['play','pause'].includes(action)&&space==='board')return 'rejected';
  if(room.visible())room.leave();
  remoteMode=true;
  try{
    if(work.meta?.id!==event.id||work.meta.revision!==event.revision)await replace(item.doc,item.meta);
    else await switchTo(space);
    if(action==='role'){
      room.toDraft();
      await room.open(q.role,q.view||'web');
      $('bridgeText').textContent='MCP 已同步';
      return 'applied'
    }
    if(space==='character'){
      if(q.clip&&!item.doc.clips.some(c=>c.name===q.clip))return 'rejected';
      if(q.clip)await actor('load',{doc:item.doc,clip:q.clip});
      if(action!=='open')await actor(action,q)
    }
    if(space==='board'){artView=q.view||artView;await refresh()}
    if(space==='map'){
      if(action==='look'){moving=false;deltaX=q.x||0;deltaY=q.y||0}
      if(action==='play')moving=true;
      if(action==='pause')moving=travel=false;
      mapControls();drawMap()
    }
    if(space==='surface'){
      if(action==='play')surfacePlaying=true;
      if(action==='pause'||action==='seek')surfacePlaying=false;
      if(q.position!=null)surfaceTime=q.position;
      drawMesh()
    }
    $('bridgeText').textContent='MCP 已同步';
    return 'applied'
  }finally{remoteMode=false}
}
let polling=false;
async function poll(){
  if(polling||!cfg)return;
  polling=true;
  try{
    const mail=await api('mail',{cursor});
    for(const event of mail.events){
      let status='rejected';
      try{status=await obey(event)}catch(err){fail(err)}
      if(status==='unsaved')note('收到外部指令。因当前有未保存修改或操作，已保留现场。',true);
      await api('ack',{uid:event.uid,status});cursor=event.uid
    }
  }catch{$('bridgeText').textContent='本地服务断开'}finally{polling=false}
}
on('help',()=>modal('织动 AI 工具箱',
  '<p><strong>角色</strong>　用已有骨架编排动作，或者直接绘制角色。内层“样例”可通过上方“导入”打开。选择「关卡联调」可以把当前角色带进地图试走。</p>'+
  '<p><strong>地图</strong>　选地形笔刷连续涂格，选物件后点击放置。按 Esc 切回选择，可把物件拖到另一格。支持独立 PNG 图层和视差。角色试走按低代价道路寻路，一次可上下一级台阶。</p>'+
  (cfg.gameOnly?'<p><strong>关卡联调</strong>　带当前角色和地图试走，查看剪影、明暗和遮挡，单独保存并导出双引擎包。WASD 按格移动，空格播放，R 回到起点。完整模式启动参数为 studio --all-tools。</p>':'<p><strong>画板</strong>　主图、标题和配色同时应用于网页、App、海报和图标。按“导出全套”得到可编辑 SVG、PNG、WebP、响应式页面、iOS 与 Android 切图。</p>')+
  '<p><strong>网格</strong>　导入单页 Spine JSON ZIP，勾选图集对应的透明模式。支持常规骨骼、加权网格、透明和部分贝塞尔轨道。原始 .skel、约束、FFD 和动态换序不支持。单段动作可按网格导入，含独立贴图的 4.2 线性区域附件包也可按分件打开。</p>'+
  '<p><strong>工作区</strong>　Ctrl+S 写入本机作品库，Ctrl+Z / Ctrl+Y 撤销重做。多入口编辑同一作品时请先保存，再用别的入口打开。底栏 CLI · MCP 可查看调用方式。</p>'+
  '<p><strong>欢迎反馈</strong>　<a id="feedbackLink" href="https://github.com/bulisheng/MotionWeave/issues/new/choose" target="_blank" rel="noopener noreferrer">在 GitHub 提建议或报告问题 ↗</a>。公开页面不会自动附带任何工程。请先去掉账号、密钥、私人路径和未公开素材。</p>',[['知道了',()=>{},'primary']],590));
on('bridge',()=>modal('自动化与本机控制',
  '<p>'+cfg.registered+' 个工具共用本机作品库。通过命令行或 MCP 调用，默认不调用云端服务。选择工作区时，桌面和命令必须指向同一路径。</p><pre>'+e(cfg.workspace)+'</pre>'+
  '<pre>mw.exe tools\nmw.exe call mw_list\nmw.exe mcp</pre><p>外部工具可用 mw_focus 打开作品并定位时间或镜头，再用 mw_receipt 核对是否执行。未保存的工作不会被强制切换。</p>',
  [['关闭',()=>{},'primary']]));
for(const b of all('[data-space]'))b.onclick=task(async()=>{if(!room||!room.leave())return;await switchTo(b.dataset.space);if(b.dataset.space==='board')await refresh()});
on('undo',()=>history('undo','redo'));on('redo',()=>history('redo','undo'));
on('minus',()=>zoom(scale/1.25));on('plus',()=>zoom(scale*1.25));on('fit',fitView);on('zoom',fitView);
window.addEventListener('keydown',ev=>{
  if($('playScreen').open)return;
  if(ev.key==='Escape')$('menu').hidden=true;
  if($('overlay').open)return;
  if((ev.ctrlKey||ev.metaKey)&&ev.key.toLowerCase()==='s'){ev.preventDefault();save().catch(fail);return}
  if(room?.visible())return;
  if(['INPUT','TEXTAREA','SELECT'].includes(document.activeElement.tagName))return;
  if((ev.ctrlKey||ev.metaKey)&&['z','y'].includes(ev.key.toLowerCase())){ev.preventDefault();$(ev.key.toLowerCase()==='z'?'undo':'redo').click();return}
  if(ev.key==='f'||ev.key==='F')fitView();
  if(kind==='map'&&ev.key==='Escape')pickTool('select');
  if(kind==='map'&&ev.key==='Delete')deleteProp();
  if(ev.code==='Space'&&kind==='surface'){ev.preventDefault();$('meshPlay').click()}
});
window.addEventListener('beforeunload',ev=>{if(busy||level?.dirty()||Object.values(slots).some(s=>s.dirty)){ev.preventDefault();ev.returnValue=''}});
let last=performance.now();
function tick(t){
  let dt=Math.min(.1,(t-last)/1000);last=t;
  if(kind==='surface'&&surfacePlaying&&doc()){
    surfaceTime+=dt/doc().clip.duration;
    if(surfaceTime>=1){if(doc().loop||lab)surfaceTime%=1;else{surfaceTime=1;surfacePlaying=false}}
    drawMesh()
  }
  if(kind==='map'&&mapData&&(moving||travel)){
    if(moving){
      mapClock+=dt*.61;deltaX=76*Math.sin(mapClock);deltaY=28*Math.sin(mapClock*1.5);
      $('lookX').value=deltaX;$('panValue').textContent=Math.round(deltaX)+' px'
    }
    if(travel)walkPercent=(walkPercent+dt/(.32*Math.max(1,mapData.check.path.length)))%1;
    drawMap()
  }
  requestAnimationFrame(tick)
}
async function boot(){
  setBusy(true,'正在载入');
  cfg=await api('boot');cursor=cfg.cursor;
  slots.map.doc=cfg.intro;slots.board.doc=cfg.art;
  aiProvider=cfg.modelsEnabled.codex?'codex':'local';modelPicker();
  document.body.classList.toggle('games',cfg.gameOnly);
  document.querySelector('[data-space=board]').hidden=cfg.gameOnly;
  level=startPlaytest({api,task,download,note,lessons:cfg.lessons,openItem:async (p,current)=>{
    if(current){room.leave();await switchTo(tag[p.format],true);if(kind==='character')await actor('fit');return true}
    if(!await replace(p,null,true))return false;
    room.leave();room.toDraft();return true
  }});
  connectRoom();
  on('levelOpen',launchLevel);
  await switchTo(cfg.gameOnly?'character':'board',true);
  if(cfg.gameOnly)slots.character.doc=(await actor('get')).doc;
  await room.open('director');
  new ResizeObserver(()=>{if(kind==='map')drawMap()}).observe($('stage'));
  $('workspace').dataset.ready='true';setInterval(poll,1150);requestAnimationFrame(tick)
}
boot().catch(fail)

function directSurface(){
  const current=active(),source=doc(),revision=current.seq;
  surfacePlaying=false;
  const roleItems=[['','不参与'],...Object.entries(cfg.roles)];
  const fields=source.clip.ids.map((id,i)=>{
    const prior=source.binding?.find(a=>a.joint===id);
    return '<div class="row binding" data-joint="'+i+'"><span title="'+e(id)+'">'+e(id)+'</span><select aria-label="部位">'+options(roleItems,prior?.role||'')+'</select><select aria-label="侧向">'+options([['1','中 / 右'],['-1','左侧']],String(prior?.side||1))+'</select><input title="影响倍率" type="number" step=".05" min=".05" max="2" value="'+(prior?.weight||1)+'"><input title="跟随延迟" type="number" min="0" max=".4" step=".01" value="'+(prior?.lag||0)+'"></div>'
  }).join('');
  const tpl=source.name==='Puffstar'?'小鲸鱼慢慢上下浮动，摆动尾鳍和胸鳍，星星轻轻弹起，做成 3 秒循环。':'身体先下沉再向前发力，末端延迟跟随，回到初始位置。';
  modal('为当前网格创作新动作','<p>只用原始绑定姿势和关节映射。模型只接收你的文字和通用部位名，不接收图片、原始 ID 或动作曲线。结果会存为独立作品。</p>'+
    select('模型','motionProvider',[['codex','Codex · '+cfg.models.codex],['local','本地 · '+cfg.models.local]],aiProvider)+
    '<textarea maxlength="900" id="motionPrompt">'+e(tpl)+'</textarea>'+checked('循环播放','repeatSurface',true)+
    '<div class="row binding legend"><span>原骨骼名</span><b>通用部位</b><b>方向</b><b>幅度</b><b>延迟</b></div><div class="bindingTable">'+fields+'</div><div class="fine" id="surfaceMsg">同一部位的左右关节可以共用一条模型通道。请先核对自动识别结果。</div>',
    [['生成独立动作',async()=>{
      const provider=$('motionProvider').value,prompt=$('motionPrompt').value.trim(),loop=$('repeatSurface').checked;
      const binding=all('[data-joint]').map(row=>{
        const inputs=row.querySelectorAll('select,input'),joint=source.clip.ids[Number(row.dataset.joint)];
        return {joint,role:inputs[0].value,side:+inputs[1].value,weight:+inputs[2].value,lag:+inputs[3].value}
      }).filter(b=>b.role);
      if(!binding.length||!prompt)throw Error('请指定至少一个关节并填写动作说明');
      if(provider==='codex'&&!confirm('使用当前 Codex 订阅生成动作，只发送描述与部位类型，继续吗？'))return false;
      const info=$('surfaceMsg');info.textContent='正在生成和计算网格，请稍候…';busy=true;
      try{
        const r=await api('ai',{kind:'surface',doc:source,provider,modelName:cfg.models[provider],prompt,loop,binding,confirmCloud:provider==='codex'});
        const meta=await api('save',{doc:r.doc});
        if(current===active()&&current.seq===revision&&!current.dirty){
          await replace(r.doc,meta);surfacePlaying=true
        }
        note('已存入作品库 · '+meta.title+' · '+r.info.elapsed+' 秒')
      }catch(err){info.textContent='原作品已保留，可检查参数后重试。';throw err}finally{busy=false}
    },'primary']],620)
}

async function compareSaved(){
  const data=await api('list'),candidates=data.projects.filter(row=>row.kind==='surface');
  if(!candidates.length)return note('请先将要对照的另一个网格动画保存到作品库。',true);
  const choices=candidates.map(row=>[row.id,row.title+' · v'+row.revision+' · '+row.id.slice(-5)]);
  modal('和作品库动作比较',select('参考片段','compareId',choices,choices[0][0])+'<p>沿各自动画时长等比分成 12 段，在每段中点比较轮廓和前景颜色。同名骨架还会计算关节偏差。</p>',
    [['开始对照',async()=>{
      const one=doc(),two=(await api('open',{id:$('compareId').value})).doc;
      const stats=await api('compare',{doc:one,reference:two});
      lab={custom:true,stats,versions:[{...one,view:stats.views[0]},{...two,view:stats.views[1]}]};
      surfaceMode='all';surfacePlaying=false;surfaceTime=.35;await refresh()
    },'primary']])
}

function makeIllustration(){
  modal('用 Codex 绘制矢量主图','<p>输入轮廓、颜色和构图要求。只发送本次描述，使用已有订阅额度。成功后替换画板主图并保留撤销，导出包会附上可编辑的 SVG 源图。</p>'+
    '<textarea id="visualPrompt" maxlength="900">圆润的珊瑚橙色专注计时器，奶油色表盘，墨绿色指针，薄荷色叶子，轻微俯视。</textarea><p id="vprogress"></p>',
    [['确认使用订阅并生成',async()=>{
      const input=$('visualPrompt').value.trim(),prior=active(),seq=prior.seq,base=copy(doc());
      if(!input)throw Error('请输入描述');
      const msg=$('vprogress');msg.textContent='正在绘制…';busy=true;
      try{
        const r=await api('ai',{kind:'visual',provider:'codex',prompt:input,modelName:cfg.models.codex,confirmCloud:true});
        delete base.image;base.illustration=r.illustration;base.scale=1;
        if(active()!==prior||prior.seq!==seq){await api('save',{doc:base});note('已将生成结果另存到作品库');return}
        before();prior.doc=base;mark();await refresh();note('已生成独立矢量图 · '+r.info.elapsed+' 秒')
      }catch(err){msg.textContent='当前图像未改变。';throw err}finally{busy=false}
    },'primary']])
}


async function launchLevel(){
  if(busy||room.pending())throw Error('请等当前任务结束');
  const src=lastHero==='surface'&&slots.surface.doc?{doc:slots.surface.doc}:actorReady?await actor('get'):{doc:(await api('art-sample',{key:'post'})).doc};
  if(actorReady)await actor('stop');
  surfacePlaying=false;moving=travel=false;
  const chosen=room.visible()&&kind==='character'&&$('reviewClip')?$('reviewClip').value:src.clip;
  const pack={format:'mw-level-1',world:slots.map.doc,actor:src.doc,clip:chosen,size:122,lift:src.doc.bones?.some(b=>b.id==='farWing')?30:0,pace:.46,follow:.15};
  await level.open(pack,null,0,false,true);
}
function connectRoom(){
  let currentClip=null;
  room=startRoom({
    api,modal,task,note,fail,download,convert,data:getData,save,launchLevel,
    design:(job,add)=>showGuide(cfg.lessons,modal,job,add),
    source:async()=>{
      if(kind==='character'){
        const result=await actor('get');currentClip=result.clip;return result.doc
      }
      currentClip=null;return doc()
    },
    seq:()=>[kind,uiSeq,active().seq,currentClip].join('-'),dirty:()=>active().dirty,
    clip:()=>currentClip,label:()=>lang[kind],kind:()=>kind,cfg:()=>cfg,block:f=>busy=f,
    provider:v=>{if(v){aiProvider=v;modelPicker()}return aiProvider},
    open:async(next,meta=null)=>{
      if(busy)throw Error('请等待当前生成完成');
      const accepted=await replace(next,meta,false);
      if(accepted)currentClip=null;
      return accepted
    },
    commit:async(next,clip)=>{
      if(tag[next.format]!==kind)throw Error('当前工作区与候选类型不同，请另存');
      if(kind==='character'){
        await actor('commit',{doc:next,clip:clip||currentClip});
        uiSeq++;active().doc=next;active().dirty=true;view()
      }else{
        before();active().doc=next;mark();
        if(kind==='map')mapData=null;
        if(kind==='surface'){lab=null;surfacePlaying=false;surfaceTime=0}
        await refresh()
      }
    },
    editor:async(target)=>{
      if(kind==='board')artView=target;
      if(kind==='character'){await actor('fit');return}
      await switchTo(kind,true)
    },
    play:clip=>{
      if(kind==='character')actor('play',{clip}).catch(fail);
      if(kind==='surface'){surfaceTime=0;surfacePlaying=true}
    }
  });
  on('launchRoom',()=>room.open('director',artView));
  on('projectDirection',async()=>{
    if(!room.visible())await room.open('director',artView);
    room.settings()
  });
  on('quality',()=>room.open('review',artView));
  for(const b of all('button[data-i]'))if(!b.getAttribute('aria-label')&&b.title)b.setAttribute('aria-label',b.title)
}
