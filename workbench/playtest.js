import {rest,paint,images as loadTextures} from '/scene.js';
import {Player} from '/surface.js';
import {icon} from '/icons.js';

const $=s=>document.getElementById(s);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const opt=(k,v)=>'<option value="'+esc(k)+'">'+esc(v)+'</option>';
const mat=()=>{const c=document.createElement('canvas');c.width=1280;c.height=820;return c};
const png=v=>'data:image/png;base64,'+v;
const clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
const makeButton=(key,title,symbol,cl='')=>'<button id="'+key+'" class="'+cl+'">'+icon(symbol,15)+'<span>'+title+'</span></button>';

export function showGuide(cards,modal,role,insert){
 const sorted=cards.slice().sort((a,b)=>Number(b.role.includes(role))-Number(a.role.includes(role)));
 const lines=sorted.map((c,i)=>'<details class="principle" '+(i===0?'open':'')+'><summary>'+esc(c.title)+'</summary>'+
   '<p>'+esc(c.reason)+'</p><strong>试一遍</strong><p>'+esc(c.tryIt)+'</p><a href="'+esc(c.url)+'" rel="noopener noreferrer" target="_blank">'+
   esc(c.source)+' ↗</a><small>'+esc(c.read)+'</small>'+(c.also?'<a href="'+esc(c.also)+'" rel="noopener noreferrer" target="_blank">作者补充文章 · 反馈与界面惯例 ↗</a>':'')+
   (insert&&c.role.includes(role)?'<button class="secondary" data-lesson="'+i+'">加入本次要求</button>':'')+'</details>').join('');
 modal('画面怎么读 · 设计与心理学','<p>先找主体，再看动作与路线。下面是对原理的应用建议，适用与否请用自己的游戏镜头和玩家反馈判断。</p>'+lines,[],684);
 document.querySelectorAll('[data-lesson]').forEach(btn=>btn.onclick=()=>{
   try{insert(sorted[Number(btn.dataset.lesson)].brief);$('overlay').close()}catch(err){$('problem').textContent=err.message}
 })
}

export function startPlaytest(host){
 const box=$('playScreen'),{api,download}=host;
 let doc,meta,original,info,world,art,textures,player,surface,clip,base,phase=0,running=false,manual=null,manualSeconds=0;
 let generation=0,serial=0,loading=false,working=false,dirty=false,raf,trial=null,timer;
 let view='normal',guides=true,clock=0;
 const mask=mat(),ink=mat();
 const setting=(id,label,lo,hi,step,unit)=>'<label class="adjustLevel"><span>'+label+' <output id="val-'+id+'"></output></span>'+
     '<input data-unit="'+unit+'" id="lv-'+id+'" type="range" min="'+lo+'" max="'+hi+'" step="'+step+'"></label>';
 const message=(text,bad=false)=>{const node=$('levelNote');if(node){node.textContent=text;node.classList.toggle('error',bad)}};
 const guard=fn=>async ev=>{try{await fn(ev)}catch(e){message(e.message||String(e),true)}};
 const on=(id,cb)=>$(id).onclick=guard(cb);
 const status=()=>{$('lvStatus').textContent=(meta?'关卡 v'+meta.revision:'关卡草稿')+(dirty?' · 未保存':'')};
 function header(){
   return '<div class="lvTop">'+makeButton('closeLevel','返回工作台','left')+'<div class="lvName"><strong>关卡联调</strong><span id="lvStatus"></span></div>'+
    '<div class="fill"></div>'+makeButton('lvSave','保存关卡','save','secondary')+makeButton('lvSource','工程文件','folder')+
    '<select id="lvEngine" aria-label="目标引擎"><option value="both">Godot + Unity</option><option value="godot">Godot</option><option value="unity">Unity</option></select>'+
    makeButton('lvExport','导出关卡','export','primary')+'</div>'
 }
 function layout(library){
   const list=(k,keys)=>opt('current','当前 · '+(k==='actor'?doc.actor:doc.world).title)+
     '<optgroup label="内置样例">'+keys.map(([id,n])=>opt('seed-'+id,n)).join('')+'</optgroup>'+
     '<optgroup label="作品库">'+library.filter(p=>k==='actor'?['character','surface'].includes(p.kind):p.kind==='map')
       .map(p=>opt(p.id,p.title+' · v'+p.revision+' · '+p.id.slice(-5))).join('')+'</optgroup>';
   const select=(key,name,options)=>'<label class="lvList">'+name+'<select id="'+key+'">'+options+'</select></label>';
   const cards=host.lessons.filter(c=>['group','mass','pose','color'].includes(c.id)).map(c=>'<details class="guideMini"><summary>'+esc(c.title)+'</summary><p>'+esc(c.tryIt)+'</p></details>').join('');
   return header()+'<aside class="lvLeft"><h3>场景素材</h3>'+select('lvActor','角色或网格',list('actor',[['post','阿渡'],['keeper','桥伯'],['muhe','木禾']]))+
     select('lvClip','动作片段','')+select('lvWorld','地图',list('world',[['town','夜灯镇'],['windmill','风车驿站']]))+
     '<p id="lvCast"></p><div class="lvEdit">'+makeButton('editHero','改动作','bone')+makeButton('editWorld','改地图','layer')+'</div>'+
     '<h3>比例与镜头</h3>'+setting('size','角色长边',28,260,1,' px')+setting('lift','离地高度',-32,180,1,' px')+
     setting('pace','每格用时',.12,2,.01,' s')+setting('follow','镜头跟随',0,.4,.01,'%')+
     '<p>关卡保存两份素材的当前快照。调整参数不会改写原角色或地图。</p></aside>'+
     '<section class="lvMiddle"><div class="lvToolbar"><div class="switch"><button data-vision="normal">原色</button><button data-vision="mono">灰阶</button><button data-vision="silhouette">角色剪影</button></div>'+
     '<div class="fill"></div><label><input id="lvGuides" type="checkbox" checked>路线提示</label></div>'+
     '<div id="lvViewport"><canvas id="lvCanvas" width="1280" height="820" tabindex="0" aria-label="关卡预演，WASD 按格移动"></canvas><p id="trialMessage" hidden></p></div>'+
     '<div class="lvTransport">'+makeButton('lvRun','试走','play','primary')+makeButton('lvReset','起点','undo')+
     '<input id="lvSeek" type="range" aria-label="路线进度" min="0" max="1000" value="0"><output id="lvTime"></output></div>'+
     '<div class="lvKeys"><div class="lvPad">'+[['a','↖ A'],['w','W ↗'],['s','↙ S'],['d','D ↘']].map(([key,n])=>'<button data-keypad="'+key+'">'+n+'</button>').join('')+
     '</div><div><strong id="lvPosition"></strong><p id="levelNote" role="status"></p></div></div></section>'+
     '<aside class="lvRight"><h3>玩家能看清吗</h3><p id="lvRoute"></p><div id="lvBlock"></div>'+
     makeButton('lvAudit','检查沿途遮挡','eye','wide secondary')+'<div id="lvReport"><p>取九个位置，找出角色被遮挡最多和明暗最接近背景的画面。</p></div>'+
     '<h3>第一眼找主角</h3><p>随机停一帧，隐藏路线提示。画面消失后，凭记忆点击刚才的角色位置。</p><label class="timeChoice">显示时间<select id="exposure"><option value="600">0.6 秒</option><option value="1200" selected>1.2 秒</option><option value="2400">2.4 秒</option></select></label>'+
     makeButton('lvTrial','开始短看','clock','wide secondary')+'<p id="trialResult" role="status"></p>'+
     '<h3>检查手册</h3>'+cards+'</aside>'
 }
 function buttons(){
   if(!box.open)return;
   const blocked=loading||working||!info?.check.ok||!!trial;
   for(const id of ['lvRun','lvSeek','lvReset','lvExport','lvAudit'])$(id).disabled=!!blocked;
   for(const node of box.querySelectorAll('[data-keypad]'))node.disabled=!!blocked;
   for(const node of box.querySelectorAll('.lvLeft input,.lvLeft select,.lvLeft button,#exposure,#lvSave,#lvSource,#lvEngine,#lvGuides,[data-vision]'))node.disabled=!!(working||trial||loading);
   $('lvTrial').disabled=!!(working||loading||!info?.check.ok);
   $('lvRun').querySelector('span').textContent=running?'暂停':phase>=1||manual?'重播':'试走';
   $('lvRun').querySelector('svg').outerHTML=icon(running?'pause':'play',15);
   $('lvTrial').querySelector('span').textContent=trial?'取消短看':'开始短看';
   for(const node of box.querySelectorAll('[data-vision]')){
     node.setAttribute('aria-pressed',String(view===node.dataset.vision));node.classList.toggle('on',view===node.dataset.vision)
   }
 }
 function mark(){
   serial++;dirty=true;status();
   $('lvReport').innerHTML='<p>素材或设置已变化，请重新检查。</p>';$('trialResult').textContent=''
 }
 function updateValues(){
   for(const id of ['size','lift','pace','follow']){
     const slider=$('lv-'+id);
     slider.value=doc[id];$('val-'+id).textContent=(id==='follow'?Math.round(doc[id]*100):doc[id])+slider.dataset.unit
   }
 }
 function controls(){
   const actor=doc.actor;
   $('lvClip').innerHTML=info.surface?opt('surface',actor.title):actor.clips.map(k=>opt(k.name,k.name+' · '+k.duration+' 秒')).join('');
   $('lvClip').value=info.clip;
   $('lvCast').textContent=(info.surface?'网格动作':actor.bones.length+' 根骨骼')+' · '+(info.loop?'循环':'单次')+' · '+doc.world.layers.length+' 层地图';
   $('lvRoute').textContent=info.check.ok?'起点到终点共 '+info.route.length+' 格，预计 '+info.length.toFixed(2)+' 秒。':'这张地图无法交付';
   $('lvBlock').innerHTML=info.check.issues.map(s=>'<p class="error">'+esc(s)+'</p>').join('');
   updateValues();buttons();status()
 }
 async function load(p){
   const seq=++generation;
   loading=true;running=false;manual=null;buttons();
   message('正在载入图层和角色…');
   let nextPlayer;
   try{
     const result=await api('play-build',{doc:p});
     const pics=new Map();
     await Promise.all(Object.entries(result.scene.art).map(async ([k,v])=>{
       const im=new Image();im.src=png(v);await im.decode();pics.set(k,im)
     }));
     let nextSurface,nextTex;
     if(result.info.surface){
       nextSurface=document.createElement('canvas');nextSurface.width=nextSurface.height=512;
       nextPlayer=new Player(nextSurface,true);
       await nextPlayer.load({...p.actor,view:result.info.view});
     }else nextTex=await loadTextures(p.actor);
     if(seq!==generation||!box.open){nextPlayer?.gl.getExtension('WEBGL_lose_context')?.loseContext();return}
     player?.gl.getExtension('WEBGL_lose_context')?.loseContext();
     doc=p;info=result.info;world=result.scene;art=pics;textures=nextTex;player=nextPlayer;surface=nextSurface;
     delete world.art;
     base=new Map(doc.world.layers.map(s=>[s.id,s]));
     clip=p.actor.clips?.find(c=>c.name===info.clip);
     doc.clip=info.clip;
     phase=0;manual=null;
     controls();render();
     message(info.check.ok?'空格播放或暂停。用 WASD 逐格移动，R 返回起点。':'请修复右侧列出的通路问题。',!info.check.ok);
     box.dataset.ready='true'
   }finally{if(seq===generation){loading=false;buttons()}}
 }
 function updatePose(){
   if(!info)return;
   info.length=(info.route.length-1)*doc.pace;
   $('lvRoute').textContent=info.check.ok?'起点到终点共 '+info.route.length+' 格，预计 '+info.length.toFixed(2)+' 秒。':'这张地图无法交付';
   info.scale=info.original.scale*doc.size/info.original.size;
   info.ox=info.original.ox*doc.size/info.original.size;
   info.oy=(info.original.oy+info.original.lift)*doc.size/info.original.size-doc.lift;
   updateValues();render()
 }
 function feet(){
   const n=info.route.length-1;
   if(manual)return manual;
   if(n<1)return info.check.nodes[0]||{x:640,y:410,i:0,j:0};
   const f=n*phase,i=Math.min(n-1,Math.floor(f)),a=info.route[i],b=info.route[i+1];
   return {...info.route[Math.round(f)],x:a.x+(b.x-a.x)*(f-i),y:a.y+(b.y-a.y)*(f-i)}
 }
 function drawGuides(ctx,x,y){
   const path=info.route;
   if(!path.length)return;
   ctx.save();ctx.translate(-x,-y);ctx.beginPath();
   path.forEach((q,n)=>n?ctx.lineTo(q.x,q.y):ctx.moveTo(q.x,q.y));
   ctx.strokeStyle='#071b20be';ctx.lineWidth=8;ctx.stroke();ctx.setLineDash([8,6]);ctx.strokeStyle='#fff2b3';ctx.lineWidth=3;ctx.stroke();ctx.setLineDash([]);
   ctx.lineWidth=4;ctx.font='bold 17px Microsoft YaHei';ctx.textAlign='center';
   for(const [q,label] of [[path[0],'起'],[path.at(-1),'终']]){
     ctx.beginPath();ctx.strokeStyle='#14282a';ctx.fillStyle=label==='起'?'#92e7dc':'#ffde81';
     if(label==='起')ctx.arc(q.x,q.y,20,0,Math.PI*2);
     else{ctx.moveTo(q.x,q.y);ctx.lineTo(q.x,q.y-58);ctx.lineTo(q.x+44,q.y-58);ctx.lineTo(q.x+34,q.y-40);ctx.lineTo(q.x+44,q.y-24);ctx.lineTo(q.x,q.y-24)}
     ctx.fill();ctx.stroke();ctx.fillStyle='#122325';ctx.fillText(label,q.x+(label==='起'?0:17),q.y+(label==='起'?6:-34))
   }
   ctx.restore()
 }
 function render(){
   if(!box.open||!info||trial?.state==='memory')return;
   const ctx=$('lvCanvas').getContext('2d'),q=feet();
   const x=clamp((q.x-640)*doc.follow,-78,78),y=clamp((q.y-410)*doc.follow,-46,46);
   const px=q.x-x*info.land+info.ox,py=q.y-y*info.land+info.oy;
   const elapsed=manual?manualSeconds:phase*info.length;
   const t=info.loop?elapsed%info.duration:Math.min(info.duration,elapsed);
   let cut=world.actorBase;
   for(const sp of world.props)if(sp.y<=q.y+y*(info.props-info.land))cut=sp.order+1;
   const pen=ink.getContext('2d');
   pen.clearRect(0,0,ink.width,ink.height);
   if(info.surface){
     player.draw(t/info.duration);
     const side=512*info.scale;pen.drawImage(surface,px-side/2,py-side/2,side,side)
   }else paint(pen,doc.actor,textures,rest(doc.actor,clip,t),new DOMMatrix().translate(px,py).scale(info.scale,-info.scale));
   if(view==='silhouette'&&!trial){
     pen.save();pen.globalCompositeOperation='source-in';pen.fillStyle='#111a20';pen.fillRect(0,0,1280,820);pen.restore()
   }
   const overlay=mask.getContext('2d',{willReadFrequently:true});
   if(trial){overlay.clearRect(0,0,1280,820);overlay.drawImage(ink,0,0);overlay.globalCompositeOperation='destination-out'}
   ctx.globalAlpha=1;ctx.fillStyle='#141724';ctx.fillRect(0,0,1280,820);
   let placed=false;
   for(const sp of world.pictures){
      if(!placed&&sp.order>cut){if(info.check.ok)ctx.drawImage(ink,0,0);placed=true}
      const layer=base.get(sp.layer);
      if(!layer.visible||!layer.alpha)continue;
      const args=[art.get(sp.key),sp.x-x*layer.depth,sp.y-y*layer.depth,sp.w,sp.h];
      ctx.globalAlpha=layer.alpha;ctx.drawImage(...args);ctx.globalAlpha=1;
      if(trial&&placed){overlay.globalAlpha=layer.alpha;overlay.drawImage(...args);overlay.globalAlpha=1}
   }
   overlay.globalCompositeOperation='source-over';
   if(!placed&&info.check.ok)ctx.drawImage(ink,0,0);
   if(guides&&!trial)drawGuides(ctx,x*info.land,y*info.land);
   $('lvCanvas').style.filter=!trial&&view==='mono'?'grayscale(1)':'none';
   const start=doc.world.spawn,end=doc.world.exit;
   const where=q.i===start[0]&&q.j===start[1]?' · 起点':q.i===end[0]&&q.j===end[1]?' · 到达终点':'';
   $('lvPosition').textContent=trial?'请记住主角的位置':!info.check.ok?'路线不可用':(manual?'自由试走':'路线预演')+'　格子 ('+q.i+', '+q.j+')'+where;
   $('lvTime').textContent=manual?'自由移动':(phase*info.length).toFixed(2)+' / '+Math.max(0,info.length).toFixed(2)+' s';
   $('lvSeek').value=String(Math.round(phase*1000))
 }
 function seek(t,run=false){
   phase=clamp(t,0,1);manual=null;running=run&&info.check.ok;buttons();render()
 }
 function step(key){
   if(loading||working||!info?.check.ok||trial)return;
   const dir={w:[0,-1],s:[0,1],a:[-1,0],d:[1,0]}[key];
   const q=feet();
   const dest=info.check.nodes.find(n=>n.i===q.i+dir[0]&&n.j===q.j+dir[1]);
   running=false;buttons();
   if(!dest||Math.abs(dest.z-q.z)>1){message('这一步有障碍、越界或高差过大，当前位置保留。',true);return}
   if(!manual)manualSeconds=phase*info.length;
   manual=dest;
   message('自由试走中。空格回到推荐路线，R 返回起点。');render();buttons()
 }
 function tick(t){
   if(!box.open)return;
   const dt=Math.min(.08,(t-clock)/1000);clock=t;
   if(!loading&&!trial&&!working&&!document.hidden){
     if(manual){manualSeconds+=dt;render()}
     else if(running){phase=Math.min(1,phase+dt/info.length);render();if(phase>=1){running=false;buttons();message('已到达终点。可调整动作、检查沿途或导出关卡。')}}
   }
   raf=requestAnimationFrame(tick)
 }

 function frozen(){info.original={size:doc.size,lift:doc.lift,ox:info.ox,oy:info.oy,scale:info.scale}}
 async function choose(el,type){
   const value=el.value,previous=el.dataset.known||'current';
   const pick=value==='current'?original[type]:value.startsWith('seed-')?(await api('art-sample',{key:value.slice(5)})).doc:(await api('open',{id:value})).doc;
   const next={...doc,[type]:pick};
   if(type==='actor'){
      delete next.clip;
      next.lift=pick.bones?.some(b=>b.id==='farWing')?30:0
   }
   try{
     await load(next);frozen();el.dataset.known=value;mark()
   }catch(e){el.value=previous;throw e}
 }
 function line(){
   return '已在 '+info.route.length+' 格路线中抽查九帧。点右侧缩略图可回到现场。'
 }
 async function audit(){
   running=false;manual=null;working=true;buttons();render();
   const call=serial;
   message('按相同路线测量每个位置的遮挡和明暗…');
   try{
     const r=await api('play-check',{doc});
     if(call!==serial||!box.open)return;
     if(!r.ok)throw Error(r.issues.join('、'));
     const dim=r.samples.find(v=>v.phase===r.lowestLumaPhase);
     $('lvReport').innerHTML='<p>九帧抽查，点击一帧返回现场。</p><div class="tiles9">'+
        r.samples.map(v=>'<button class="taken" data-phase="'+v.phase+'" title="进度 '+(v.phase*100)+'%，可见 '+(v.visible*100).toFixed(1)+'%"><img alt="路线采样" src="'+png(v.image)+'"><span>'+Math.round(100*v.visible)+'%</span></button>').join('')+
        '</div><button class="wide jump" data-phase="'+r.worstPhase+'">最低可见面积　'+(r.minVisible*100).toFixed(1)+'% ↗</button>'+
        '<button class="wide jump" data-phase="'+dim.phase+'">最小明暗差　'+dim.luma.toFixed(1)+' / 255 ↗</button>'+
        '<details class="guideMini"><summary>这些数值怎么算？</summary><p>可见面积按透明度加权，扣除出框和前方物件遮挡。明暗差取角色和身后画面的亮度差绝对值，按可见面积加权。低值只定位值得复查的帧，不能判断美术好坏。</p></details>';
     box.querySelectorAll('[data-phase]').forEach(b=>b.onclick=()=>{if(working||loading||trial)return;seek(+b.dataset.phase);message('正在复查路线进度 '+Math.round(100*phase)+'%。可切换灰阶或剪影。')});
     seek(r.worstPhase);message(line())
   }finally{working=false;buttons()}
 }
 function finishTrial(){
   clearTimeout(timer);trial=null;box.classList.remove('recall');$('trialMessage').hidden=true;
   buttons();render()
 }
 function startTrial(){
   if(trial){finishTrial();message('短看已取消。');return}
   running=false;manual=null;
   phase=(1+crypto.getRandomValues(new Uint32Array(1))[0]%7)/8;
   trial={state:'show'};buttons();render();$('trialResult').textContent='';
   message('短看中 · 请记住刚才主角所在的位置。');
   $('lvCanvas').focus();
   timer=setTimeout(()=>{
      if(!trial||!box.open)return;
      if(document.hidden){finishTrial();return}
      trial.state='memory';
      const ctx=$('lvCanvas').getContext('2d');ctx.fillStyle='#16241f';ctx.fillRect(0,0,1280,820);
      $('trialMessage').hidden=false;$('trialMessage').textContent='点击刚才主角所在的位置';
      box.classList.add('recall');message('在空白画面中点一下。按 Esc 取消。')
   },Number($('exposure').value))
 }
 function answer(ev){
   if(trial?.state!=='memory')return;
   const r=$('lvCanvas').getBoundingClientRect(),x=(ev.clientX-r.left)*1280/r.width,y=(ev.clientY-r.top)*820/r.height;
   const a=mask.getContext('2d').getImageData(0,0,1280,820).data;
   let dist=Infinity;
   for(let i=3;i<a.length;i+=4)if(a[i]>=128){const k=(i-3)/4;dist=Math.min(dist,(x-k%1280)**2+(y-Math.floor(k/1280))**2)}
   finishTrial();const ctx=$('lvCanvas').getContext('2d');
   ctx.beginPath();ctx.arc(x,y,13,0,2*Math.PI);ctx.strokeStyle='#111';ctx.lineWidth=7;ctx.stroke();ctx.strokeStyle='white';ctx.lineWidth=3;ctx.stroke();
   $('trialResult').textContent=Number.isFinite(dist)?'点击距角色可见轮廓最近 '+Math.round(Math.sqrt(dist))+' px。数值基于 1280 × 820 画布，仅供这次复查。':'这一帧未测到足够可见的角色，请先检查遮挡。';
   message('白圈是刚才的选择。单次结果只留在本次界面，不参与自动评分。')
 }
 async function save(){
   if(working||loading||trial)return;
   working=true;buttons();running=false;
   try{
      const next=await api('save',{doc,id:meta?.id,base:meta?.revision});
      meta=next;dirty=false;status();message('已存入作品库 · '+meta.title+' v'+meta.revision)
   }finally{working=false;buttons()}
 }
 async function deliver(mode){
   working=true;running=false;buttons();
   try{
     message('正在准备交付…');
     const data=await api('export',{doc,format:mode},true);
     download(data,mode==='project'?'Playtest.mwlevel.json':'Playtest-'+mode+'.zip');
     const label=mode==='project'?'工程含原始素材和工作要求，分享前请检查。':
       (mode!=='unity'?'Godot 打开 project.godot。':'')+(mode!=='godot'?'Unity 导入 Assets，选 Tools → MotionWeave → Create '+(info.surface?'Mesh':'Rig')+' Playtest。':'');
     message('已生成文件。'+label)
   }finally{working=false;buttons()}
 }
 function leave(){
   if(working||loading)return false;
   if(trial){finishTrial();return false}
   if(dirty&&!confirm('关卡参数未保存。确定放弃本次关卡调整并返回？角色和地图原件不会改变。'))return false;
   box.close();return true
 }
 async function open(initial,record=null,start=0,play=false,live=false){
   if(box.open)return;
   original=initial;doc={...initial};meta=record;dirty=false;running=false;trial=null;info=null;
   serial++;view='normal';guides=true;
   const projects=(await api('list')).projects;
   box.innerHTML=layout(projects);box.dataset.ready='false';box.showModal();
   on('closeLevel',leave);on('lvSave',save);on('lvSource',()=>deliver('project'));on('lvExport',()=>deliver($('lvEngine').value));
   on('lvReset',()=>{seek(0);message('已回到起点。')});
   function toggle(){seek(phase>=1||manual?0:phase,!running)}
   on('lvRun',toggle);on('lvAudit',audit);on('lvTrial',startTrial);
   $('lvSeek').oninput=ev=>seek(+ev.target.value/1000);
   $('lvGuides').onchange=ev=>{guides=ev.target.checked;render()};
   for(const b of box.querySelectorAll('[data-vision]'))b.onclick=()=>{view=b.dataset.vision;buttons();render()};
   for(const b of box.querySelectorAll('[data-keypad]'))b.onclick=()=>step(b.dataset.keypad);
   $('lvCanvas').onclick=answer;
   for(const id of ['size','lift','pace','follow'])$('lv-'+id).oninput=ev=>{doc[id]=Number(ev.target.value);mark();updatePose()};
   for(const [k,v] of [['lvActor','actor'],['lvWorld','world']])$(k).onchange=guard(async ev=>{
      const node=ev.target;working=true;buttons();try{await choose(node,v)}finally{working=false;buttons()}
   });
   $('lvClip').onchange=guard(async ev=>{const next={...doc,clip:ev.target.value};await load(next);frozen();mark()});
   for(const [id,k] of [['editHero','actor'],['editWorld','world']])on(id,async()=>{
      const selected=doc[k],current=selected===original[k]&&live;
      if(!leave())return;
      await host.openItem(selected,current)
   });
   box.oncancel=ev=>{ev.preventDefault();leave()};
   box.onclose=()=>{running=false;generation++;serial++;cancelAnimationFrame(raf);clearTimeout(timer);
      player?.gl.getExtension('WEBGL_lose_context')?.loseContext();player=surface=info=world=art=textures=original=doc=manual=trial=null;box.innerHTML=''};
   box.onkeydown=ev=>{
      if(ev.ctrlKey&&ev.key.toLowerCase()==='s'){ev.preventDefault();guard(save)();return}
      if(working||trial||loading||!info?.check.ok||ev.ctrlKey||ev.altKey||ev.metaKey)return;
      if(ev.target.matches('select,textarea,input[type=text]'))return;
      const key=ev.key.toLowerCase();
      if(['w','a','s','d'].includes(key)){ev.preventDefault();step(key)}
      if(key==='r'){ev.preventDefault();seek(0)}
      if(key===' '&&!ev.target.matches('button')){ev.preventDefault();toggle()}
   };
   try{
      await load(doc);if(!box.open||!info)return;
      frozen();seek(start,play);$('lvCanvas').focus();clock=performance.now();raf=requestAnimationFrame(tick)
   }catch(e){box.close();throw e}
 }
 function remote(event){
   if(!box.open||working||loading||trial||dirty||!info||meta?.id!==event.id||meta?.revision!==event.revision)return 'unsaved';
   if(!['play','pause','seek','open'].includes(event.action))return 'rejected';
   if(event.action!=='open'&&!info.check.ok)return 'rejected';
   const phase0=event.params.position??(event.action==='play'&&phase>=1?0:phase);
   seek(phase0,event.action==='play');
   return 'applied'
 }
 return {open,remote,dirty:()=>box.open&&(dirty||working)}
}
