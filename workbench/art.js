import {images as loadTextures,frame as drawPose,box as poseBounds} from '/scene.js';
import {icon} from '/icons.js';
const $=k=>document.getElementById(k),all=(s,el=document)=>Array.from(el.querySelectorAll(s));
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const clone=structuredClone;
const opts=(values,chosen)=>Object.entries(values).map(([k,v])=>'<option value="'+esc(k)+'" '+(k===chosen?'selected':'')+'>'+esc(v.name||v)+'</option>').join('');
const input=(k,n,value,limit)=>'<label class="column"><span>'+esc(n)+'</span><input id="'+k+'" value="'+esc(value)+'" maxlength="'+limit+'"></label>';
const area=(k,n,value,limit,lines=2)=>'<label class="column"><span>'+esc(n)+'</span><textarea id="'+k+'" rows="'+lines+'" maxlength="'+limit+'">'+esc(value)+'</textarea></label>';
const field=(k,n,values,chosen)=>'<label class="column"><span>'+esc(n)+'</span><select id="'+k+'">'+opts(values,chosen)+'</select></label>';
const matte=p=>p?.proofGround==='dark'?'#17222D':p?.proofGround==='light'?'#FAF7F0':p?.brief?.colors[0]||'#F3EBD6';
const scopeNames={repair:'只修一个部件',actor:'新建分件角色',motion:'编排基础动作',keys:'编写关节关键帧',surface:'重编网格动作',visual:'只画主图',headline:'只改标题',description:'只改说明',button:'只改按钮',layout:'只改构图',board:'重写整套文案',map:'布置地图'};
const iconNames={director:'adjust',character:'bone',scene:'layer',animator:'play',illustrator:'pen',interface:'grid',review:'ok'};
const roleBy={board:'interface',character:'animator',map:'scene',surface:'animator'};
const phaseNames={draft:'未审',approved:'人工已确认',changed:'已改动，需复审',revise:'已退修'};
const sampleList=[['letter','渡口邮局','信使图鉴'],['post','阿渡','角色原画'],['keeper','桥伯','角色原画'],['muhe','木禾','修灯动作'],['valley','夜游古镇','场景画板'],['focus','拾刻','专注计时']];
const mediaInfo={press:'硬边剪影 · 套色留白',pen:'结构线 · 留出纸色',pixel:'96 格图形 · 整数像素',cel:'硬边阴影 · 平涂色块'};
const img=value=>'data:image/png;base64,'+value;
const isActor=p=>p?.format==='motionweave-1';
const isBoard=p=>p?.format==='mw-board-2';
const isMap=p=>p?.format==='mw-map-2';
const showStatus=d=>d?.signoff?phaseNames[d.signoff.state]:'未审';
const member=guide=>guide.cast.find(c=>c.id===guide.active);
const buttons=(id,ico,label,cl='')=>'<button class="'+cl+'" id="'+id+'">'+icon(ico,15)+'<span>'+esc(label)+'</span></button>';

export function startRoom(host){
  const {api,modal,task,note,fail}=host;
  const catalog=host.cfg().catalog,games=host.cfg().gameOnly;
  const examples=games?[['post','阿渡','送信 · 飞行'],['keeper','桥伯','守桥 · 站姿'],['muhe','木禾','修灯 · 接触'],['town','夜灯镇','地图 · 视差'],['windmill','风车驿站','地图 · 引导']]:sampleList;
  let live=!matchMedia('(prefers-reduced-motion: reduce)').matches;
  async function playback(p,id){
    const canvas=$('poseStage');if(!canvas)return;
    const clip=p.clips.find(k=>k.name===host.clip())||p.clips[0];
    const assets=await loadTextures(p),bounds=poseBounds(p,clip);
    if(id!==token||!visible())return;
    let t=clip.duration*.15,last=0;
    const label=()=>{$('liveToggle').textContent=live?'暂停':'播放';$('liveToggle').setAttribute('aria-pressed',String(live))};
    $('liveToggle').onclick=()=>{live=!live;if(live&&t>=clip.duration)t=0;label()};
    $('liveStep').oninput=ev=>{live=false;t=Number(ev.target.value)/1000*clip.duration;label();render()};
    function render(){
      drawPose(canvas,p,assets,clip,t,bounds,null);
      $('liveStep').value=Math.round(t/clip.duration*1000);
      $('liveTime').textContent=t.toFixed(2)+' / '+clip.duration.toFixed(2)+' s'
    }
    function tick(now){
      if(id!==token||!visible()||!canvas.isConnected)return;
      if(live&&!document.querySelector('dialog[open]')&&!document.hidden){
        t+=Math.min(.08,(now-last)/1000);
        if(t>=clip.duration){if(clip.loop)t%=clip.duration;else{t=clip.duration;live=false;label()}}
        render()
      }
      last=now;requestAnimationFrame(tick)
    }
    label();render();canvas.hidden=false;$('proof3').classList.add('still');requestAnimationFrame(tick)
  }
  let proofClip=null,layerId='',role='director',format='web',token=0,pending=false;
  let draft,guide,scope='headline',sourceKey=games?'post':'letter',qa=null,previewUrl='',loaded=new Map(),meta=null;
  const texts=new Map(),notes=new Map();
  const visible=()=>document.body.classList.contains('in-room');
  const on=(id,fn)=>{if($(id))$(id).onclick=task(fn)};
  function busy(flag){
    pending=flag;
    host.block(flag);
    for(const button of all('#room button,#room input,#room textarea,#room select')){
      if(flag){button.dataset.prev=String(button.disabled);button.disabled=true}
      else if(button.dataset.prev!=null){button.disabled=button.dataset.prev==='true';delete button.dataset.prev}
    }
  }
  function recordInput(){
    if($('jobPrompt')&&draft&&guide)texts.set(promptKey(),$('jobPrompt').value)
  }
  function promptKey(){return [guide.title,draft.title,guide.active,guide.subject,guide.use,JSON.stringify(member(guide)),role,scope,scope==='repair'?layerId:''].join('/')}
  function hint(p,scope,d){
    const q=member(d);
    const layer=p.drawing?.layers.find(v=>v.id===layerId);
    const agenda={
      repair:'只修改「'+(layer?.label||'当前部件')+'」。'+(layerId==='letter'?'在封口尖端压一枚黄铜印记。':'去掉不必要的装饰，明确功能。')+'保留原有的轮廓、关节和接触点。',
      actor:q.name+'，'+q.identity+'。'+q.outline+'。'+q.signature+'。'+q.acting+'。生成全身分件及一段循环。',
      visual:d.subject+'。保留能体现用途的部分，背景透明。',
      map:d.subject+'。从入口沿一条连续小路走到目标，路口留空，装饰疏密有别。',
      motion:q.acting+'。2.4 秒，循环。',keys:q.name+'，'+q.acting+'。保持道具接触稳定，2.4 秒循环。',
      surface:q.acting+'。先准备，动作结束后回到原位。',
      headline:'为「'+(p.brand||d.title)+'」重写两行短标题。'+d.use+'。只给有意义的动词和名词。',
      board:'为「'+(p.brand||d.title)+'」写一版简短文案。'+d.use+'。'+d.voice,
      button:'按钮明确表示「'+(catalog.buttons[p.action]||'查看主图')+'」，用 2 到 6 个字。',
      layout:'根据「'+d.use+'」选择合适的构图，保留文案与图片。',
      description:'写清楚用户下一步能做什么，不写口号。'+d.use
    };
    return agenda[scope]||d.subject
  }
  function status(s='',bad=false){
    const out=$('roleMessage');if(out){out.textContent=s;out.classList.toggle('bad',bad)}
  }
  function leave(){
    if(pending)return false;
    recordInput();document.body.classList.remove('in-room');$('room').hidden=true;
    $('launchRoom').classList.remove('on');
    all('[data-space]').forEach(b=>b.classList.toggle('on',b.dataset.space===host.kind()));
    ++token;return true
  }
  async function sync(){
    draft=await host.source();
    guide=clone(draft?.brief||(await api('art-neutral',{doc:draft})).direction);
    if(draft?.boundMember&&draft.boundMember!==guide.active)sourceKey='';
    if(meta?.title!==guide.title)meta=null
  }
  async function open(requested='director',tab='web'){
    if(pending)return;
    recordInput();await sync();qa=null;proofClip=null;
    format=tab;role=requested;scope=null;
    document.body.classList.add('in-room');$('room').hidden=false;
    $('launchRoom').classList.add('on');all('[data-space]').forEach(b=>b.classList.remove('on'));
    await paint()
  }
  async function selectSample(key){
    if(pending)return;
    recordInput();
    const value=(await api('art-sample',{key})).doc;
    if(!await host.open(value))return;
    sourceKey=key;format='web';qa=null;proofClip=null;role=isActor(value)?'character':'director';meta=null;
    await sync();await paint()
  }
  function left(){
    return '<section class="room-intro"><div class="row"><span class="kicker">当前项目</span><div class="fill"></div><button id="startNew" title="新建空白项目">'+icon('plus',13)+' 新建</button></div><button id="projectMenu" title="打开设定库"><b>'+esc(guide.title)+'</b>'+icon('arrow',14)+'</button><div class="infoLine">'+esc(catalog.products[guide.product]||'游戏素材')+'<span> / </span>'+esc(catalog.media[guide.medium].name)+'</div></section>'+
      '<div class="room-label">工作角色</div><div id="jobs">'+Object.entries(catalog.jobs).map(([id,v])=>
      '<button data-job="'+id+'" aria-pressed="'+(role===id)+'" class="'+(id===role?'selected':'')+'"><i>'+icon(iconNames[id],17)+'</i><span><b>'+v.name+'</b><small>'+v.task+'</small></span>'+icon('right',13)+'</button>').join('')+'</div>'+
      '<div class="roomFoot">'+buttons('directionBook','folder','项目设定库')+buttons('designNotes','eye','设计与心理学')+buttons('guideBtn','help','开工与交付说明')+'</div>'
  }
  function lead(){
    const c=member(guide);
    return '<div class="row"><h3>角色设定</h3><div class="fill"></div>'+buttons('castLibrary','folder','角色原稿库')+'</div><div class="castLine"><select id="castSwitch" aria-label="当前角色" '+(guide.locks.includes('cast')?'disabled':'')+'>'+
      opts(Object.fromEntries(guide.cast.map(k=>[k.id,k.name+' · '+k.identity])),guide.active)+'</select>'+
      '<button id="editCast" title="编辑角色与动作设定">'+icon('pen',15)+'</button></div>'+
      (draft.boundMember&&draft.boundMember!==guide.active?'<p class="bad">画面仍是原角色。请切回对应档案或从原稿库选择角色。</p>':'')+
      (draft.sourcePose?'<p class="originNote">当前主图取自已有动画 · '+esc(draft.sourcePose.clip)+' · '+Math.round(draft.sourcePose.position*100)+'%</p>':'')+
      '<div class="identity"><p><b>剪影</b>'+esc(c.outline||'待填写')+'</p><p><b>标志</b>'+esc(c.signature||'待填写')+'</p><p><b>习惯</b>'+esc(c.acting||'待填写')+'</p></div>'
  }
  function scopeList(){
    if(role==='animator')return host.kind()==='surface'?['surface']:['keys','motion'];
    return (catalog.actions[role]||[]).filter(k=>k!=='repair'||draft.drawing&&((role==='character'&&isActor(draft))||(role==='illustrator'&&isBoard(draft))))
  }
  function swatches(){
    return '<div class="colorKey">'+guide.colors.map((k,i)=>'<button data-swatch="'+i+'" title="'+k+' · 点击编辑" aria-label="调整'+['纸色','墨色','强调色','辅色'][i]+'"><i style="background:'+k+'"></i><span>'+k+'</span></button>').join('')+'</div>'
  }
  function right(){
    const job=catalog.jobs[role],p=draft;
    if(role==='review')return '<div class="roleHeader"><b>审稿交付</b>'+icon('ok',18)+'</div><div id="reviewContent"><p>正在做画面检查…</p></div>';
    const sl=scopeList();
    if(!sl.includes(scope))scope=sl[0]||'guide';
    if(p.drawing&&!p.drawing.layers.some(l=>l.id===layerId))layerId=p.drawing.layers.find(l=>l.role==='prop')?.id||p.drawing.layers[0].id;
    const artLocked=guide.locks.includes('art')&&['visual','actor','repair'].includes(scope);
    const badges=guide.locks.map(k=>'<small>'+icon('lock',11)+catalog.locks[k]+'</small>').join('');
    const base='<div class="roleHeader"><b>'+job.name+'</b><button id="setup" title="编辑设定">'+icon('settings',17)+'</button></div>';
    let body='<div class="jobCopy"><strong>'+esc(job.output)+'</strong><p>'+esc(job.prompt)+'</p></div>';
    if(role==='director'){
      body='<div class="block3"><div class="row"><h3>创作目的</h3><div class="fill"></div>'+buttons('editBrief','pen','编辑')+'</div>'+
      '<p class="purpose">'+esc(guide.use)+'</p><p>面向 '+esc(guide.audience)+'</p></div>'+
      '<div class="block3"><div class="row"><h3>'+esc(catalog.media[guide.medium].name)+'</h3><div class="fill"></div>'+buttons('mediaEdit','adjust','调色')+'</div><p>'+mediaInfo[guide.medium]+'</p>'+swatches()+'</div>'+
      '<div class="block3">'+lead()+'</div>'+
      '<div class="block3"><h3>避免出现</h3><p>'+esc(guide.avoid)+'</p>'+(badges?'<div class="rules">'+badges+'</div>':'')+'</div>';
      body+='<div class="jobButtons">'+buttons('setEverything','settings','编辑项目设定','secondary wide')+
        buttons('openWorkspace','send','进入'+host.label(),'primary wide')+'</div>'
    }else{
      if(role==='character'||role==='animator'||role==='illustrator')body+='<div class="block3">'+lead()+'</div>';
      if(role==='animator')body+='<details class="originNote"><summary>有原作需要还原？</summary><p>文字创作会编排新动作。已有原作可导入 Spine JSON 图集包，在「网格对照」校准。</p>'+buttons('sourceClip','open','导入参考动作','secondary wide')+'</details>';
      body+='<div class="block3">'+field('roleScope','本次只做',Object.fromEntries(sl.map(k=>[k,scopeNames[k]])),scope)+
      (scope==='repair'?field('repairLayer','目标图层',Object.fromEntries(p.drawing.layers.map(l=>[l.id,l.label+' · '+l.id])),layerId)+
       '<p>仅向模型提供这一层的笔画和文字要求，保留其余 '+(p.drawing.layers.length-1)+' 层与绑定。</p>':'')+
      '<div class="summaryLine">'+esc(catalog.media[guide.medium].name)+' · '+esc(catalog.products[guide.product]||'游戏素材')+'</div>'+
      (badges?'<div class="rules">'+badges+'</div>':'')+
      (p.signoff?.state==='revise'?'<p class="reviewNote">退修意见　'+esc(p.signoff.note)+'</p>':'')+
      area('jobPrompt','具体要求',texts.get(promptKey())??hint(p,scope,guide),900,4)+
      '<div id="suggest"><button data-suggest="less">减装饰</button><button data-suggest="'+(role==='animator'?'rhythm':role==='interface'?'plain':'identity')+'">'+(role==='animator'?'调节奏':role==='interface'?'去套话':'保识别物')+'</button><button id="resetJob">重置</button></div>'+
      field('roleProvider','模型',{'codex':'Codex · '+host.cfg().models.codex,'local':'本地 · Qwen3 4B'},host.provider())+
      '<div class="jobButtons">'+buttons('seePlan','eye','发送前核对','secondary wide')+
      buttons('createTask','pen',artLocked?'主图已锁定':'生成候选稿','primary wide')+'</div></div>'+
      (sl.includes('repair')&&p.drawing?.id==='AduWindCourier'&&!artLocked?buttons('sealedDemo','play','试一次信封返修 · 无需联网','wide secondary'):'')+
      '<div class="block3"><h3>本岗检查</h3><ul>'+job.checks.map(c=>'<li>'+esc(c)+'</li>').join('')+'</ul></div>'
    }
    return base+body+'<p id="roleMessage" role="status"></p>'
  }
  function center(){
    const p=draft,formats=isBoard(p)?{web:'网页',app:'手机',poster:'海报',icon:'图标'}:null;
    const header='<div id="stage3Header"><div><strong>'+esc(p.title)+'</strong><span>'+esc(host.label())+'</span></div>'+
      (games&&role!=='review'&&isActor(p)?'<div class="playLine"><button id="liveToggle" aria-label="播放或暂停动作">播放</button><input type="range" min="0" max="1000" id="liveStep" aria-label="预览动作进度"><output id="liveTime"></output></div>':'')+
      (formats?'<div class="switch">'+Object.entries(formats).map(([k,v])=>'<button data-format="'+k+'" class="'+(k===format?'on':'')+'">'+v+'</button>').join('')+'</div>':'')+
      '<div class="row">'+(formats?buttons('variation','layer','比构图'):'')+buttons('goEditor','pen','精修')+'</div></div>';
    let main=role==='review'?'<div class="inspection" id="inspection"></div>':
      '<div class="paper3"><img id="proof3" alt="当前作品预览"><button id="big" title="原尺寸查看">'+icon('fit')+'</button></div>';
    if(games&&role!=='review'&&isActor(p))main=main.replace('<button id="big"','<canvas id="poseStage" hidden width="820" height="820" aria-label="角色动作实时预览"></canvas><button id="big"');
    let tools='<div id="previewBar"><span class="statusDot"></span><span id="stageStatus">当前作品</span><div class="fill"></div>';
    if(!isBoard(p)&&!isMap(p)&&!games)tools+=buttons('animateProof','play','看动作');
    if(!isBoard(p)&&!games)tools+=buttons('actorToBoard','send','转到画板');
    if(games)tools+=buttons('intoLevel','play',isMap(p)?'带角色试走':'放进地图','primary');
    if(isActor(p))tools+=buttons('pinCheck','lock','查接触');
    if(role!=='review')tools+=buttons('checkNow','ok','审稿');
    tools+='</div>';
    return header+main+tools+
       '<div class="projects"><div class="examplesTitle">本机样例<span>点选即可试用，不消耗模型额度</span></div><div class="examples">'+examples.map(([key,title,c])=>
       '<button class="sample '+(sourceKey===key?'current':'')+'" data-example="'+key+'"><div><img alt="" src="/demo-'+(key==='town'?'valley':key)+'.png"></div><span><b>'+title+'</b><small>'+c+'</small></span></button>').join('')+'</div></div>'
  }
  async function paint(){
    if(!visible())return;
    const id=++token;
    const el=$('room');
    const scroll=$('jobRail')?.scrollTop||0;
    el.dataset.ready='false';
    el.innerHTML='<aside id="jobRail">'+left()+'</aside><div id="proofStage">'+center()+'</div><aside id="jobPanel">'+right()+'</aside>';
    $('jobRail').scrollTop=scroll;
    const actions=$('jobPanel').querySelector('.jobButtons');
    if(actions){
      const dock=document.createElement('div');
      dock.className='jobDock'+(role==='director'?' directorDock':'');
      dock.append(actions,$('roleMessage'));
      $('jobPanel').append(dock)
    }
    for(const b of all('button[title]',el))if(!b.hasAttribute('aria-label'))b.setAttribute('aria-label',b.title);
    for(const b of all('[data-format]',el))b.setAttribute('aria-pressed',String(b.dataset.format===format));
    $('launchRoom').classList.add('on');all('[data-space]').forEach(b=>b.classList.remove('on'));
    all('[data-job]').forEach(b=>b.onclick=task(async()=>{
      if(pending)return;
      recordInput();role=b.dataset.job;scope=null;
      if(role==='animator'&&!isActor(draft)&&host.kind()!=='surface'){
        if(isBoard(draft)&&draft.drawing?.keys){
          const res=await api('art-extract',{doc:draft});
          if(!await host.open(res.doc)){role='director';return paint()}
          await sync()
        }
      }
      await paint()
    }));
    all('[data-example]',$('room')).forEach(el=>el.onclick=task(()=>selectSample(el.dataset.example)));
    all('[data-format]').forEach(el=>el.onclick=task(async()=>{recordInput();format=el.dataset.format;await paint()}));
    on('startNew',newProject);on('projectMenu',book);on('directionBook',book);on('setup',()=>settings('work'));on('editBrief',()=>settings('work'));
    on('mediaEdit',()=>settings('style'));all('[data-swatch]').forEach(b=>b.onclick=()=>settings('style'));
    on('pinCheck',probeContact);
    on('castLibrary',gallery);on('sourceClip',()=>$('open').click());
    on('setEverything',()=>settings('work'));on('editCast',()=>settings('cast'));
    on('openWorkspace',edit);on('goEditor',edit);
    on('intoLevel',host.launchLevel);
    on('designNotes',()=>host.design(role,$('jobPrompt')?text=>{
      const field=$('jobPrompt');if(field.value.includes(text))return;
      if(field.value.length+text.length+1>900)throw Error('要求超过 900 字，请精简后再添加。');
      field.value+=' '+text;recordInput();field.focus()
    }:null));
    on('guideBtn',guideHelp);on('checkNow',async()=>{recordInput();role='review';await paint()});
    on('variation',variants);on('seePlan',()=>describe());on('createTask',()=>run());
    on('big',async()=>zoomPreview(img((await api('art-original',{doc:draft,view:format})).image)));on('animateProof',async()=>{const chosen=$('reviewClip')?.value;await edit();host.play(chosen)});
    on('actorToBoard',async()=>{await edit();await host.convert()});
    if($('roleScope'))$('roleScope').onchange=task(async ev=>{recordInput();scope=ev.target.value;await paint()});
    if($('repairLayer'))$('repairLayer').onchange=task(async ev=>{recordInput();layerId=ev.target.value;await paint()});
    on('sealedDemo',()=>run(true));
    if($('roleProvider'))$('roleProvider').onchange=()=>host.provider($('roleProvider').value);
    if($('castSwitch'))$('castSwitch').onchange=task(async ev=>{
      recordInput();const next=clone(guide);next.active=ev.target.value;
      if(!await maybeCast(next))await paint()
    });
    if($('createTask')){
      const problem=blocked();
      if(problem){$('createTask').disabled=true;status(problem,true)}
      else status('生成前可核对要求。结果先预览，采纳后才写入。')
    }
    on('resetJob',()=>$('jobPrompt').value=hint(draft,scope,guide));
    all('[data-suggest]').forEach(b=>b.onclick=()=>{const t=catalog.corrections[b.dataset.suggest];if(!$('jobPrompt').value.includes(t))$('jobPrompt').value+=t});
    $('stageStatus').textContent=escStatus();
    if(role==='review'){await inspect(id);return}
    const proof=$('proof3');
    if(!isBoard(draft))proof.classList.add('isolated');
    if(isActor(draft))proof.parentElement.style.background=matte(draft);
    let key=JSON.stringify([host.seq(),format,draft.title,host.kind()]);
    if(!loaded.has(key)){
      const r=await api('art-preview',{doc:draft,view:format,position:isActor(draft)?.15:.37,clip:host.clip()});
      if(id!==token||!visible())return;
      if(loaded.size>8)loaded.delete(loaded.keys().next().value);
      loaded.set(key,{image:img(r.image),hash:r.hash})
    }
    const preview=loaded.get(key);
    previewUrl=preview.image;proof.src=previewUrl;
    if(draft.signoff&&draft.signoff.hash!==preview.hash)$('stageStatus').textContent=phaseNames.changed;
    await proof.decode().catch(()=>{});
    if(id===token&&$('poseStage'))await playback(draft,id);
    if(id===token)el.dataset.ready='true'
  }
  function blocked(){
    if(role==='animator'&&!isActor(draft)&&host.kind()!=='surface')return '请先打开一个可动角色。例如下方的阿渡或桥伯。';
    if((role==='animator'||scope==='repair')&&draft.boundMember&&draft.boundMember!==guide.active)return '所选档案和当前绑定不一致，请先切回原角色或打开正确原稿。';
    if(scope==='repair'&&!draft.drawing)return '请先打开带分件的矢量原稿。';
    if(role==='scene'&&isMap(draft)&&guide.locks.includes('terrain')&&guide.locks.includes('art'))return '地形和内容都已锁定，请先解锁要改的部分。';
    if(guide.locks.includes('art')&&['visual','actor','repair'].includes(scope))return '主视觉已锁定，可以在项目设定中解除。';
    if(guide.locks.includes('words')&&['headline','board','description','button'].includes(scope))return '文案已锁定，仍可比较构图。';
    if(guide.locks.includes('composition')&&scope==='layout')return '构图已锁定。'
  }
  function escStatus(){
    return (host.dirty()?'有未保存修改':'当前作品')+' · '+(draft.brief?catalog.media[guide.medium].name:'未绑定设定')+
      (draft.signoff?' · '+(host.dirty()?'请复核审稿状态':showStatus(draft)):'')
  }
  async function edit(){
    if(!leave())return;
    await host.editor(format)
  }
  function newProject(){
    const jobs=Object.fromEntries(Object.entries(catalog.jobs).filter(([k])=>['character','scene','interface','illustrator'].includes(k)));
    modal(games?'新建游戏项目':'新建项目',
      (games?'<p>先创建一张空地图和一份设定。选角色原画可继续生成分件角色，也可以直接导入自己的角色。</p>':'<p>先说明这件作品准备给谁、用在哪里。新项目不会带入样例的主图和文案。</p>')+
      '<div class="two">'+input('newTitle','项目名','',30)+field('newProduct','产品类型',catalog.products,'game')+'</div>'+
      '<div class="two">'+field('newRole','第一步交给',jobs,'character')+field('newMedium','起始画风',catalog.media,'press')+'</div>'+
      area('newSubject','要画的主体、识别物或动作','',168,3)+input('newAudience','目标用户（可后补）','',96)+
      input('newCast','角色或物件名（可后补）','',20),
      [['创建空白稿',async()=>{
        const data={title:$('newTitle').value.trim(),subject:$('newSubject').value.trim(),product:$('newProduct').value,medium:$('newMedium').value,
          role:$('newRole').value,audience:$('newAudience').value,actorName:$('newCast').value};
        if(!data.title||!data.subject)throw Error('至少填写项目名和主体');
        const r=await api(games?'game-new':'art-new',data);
        const x=await api('save',{doc:r.doc.brief});
        const work=await api('save',{doc:r.doc});
        $('overlay').close();
        if(!await host.open(r.doc,work)){note('原稿已保留，新项目已放入作品库。');return}
        sourceKey='';meta=x;scope=null;loaded.clear();role=data.role;format=data.product==='app'?'app':'web';
        await sync();await paint();
      },'primary']],590);
    $('newProduct').onchange=()=>{
      const target=$('newProduct').value;
      $('newRole').value=target==='game'?'character':target==='brand'?'illustrator':'interface';
      $('newMedium').value=target==='game'?'press':target==='brand'?'cel':'pen'
    }
  }
  async function maybeCast(next){
    if(next.title==='渡口邮局'&&['lead','keeper'].includes(next.active)&&
      (isActor(draft)||isBoard(draft))&&['post','keeper','letter','key'].includes(sourceKey)){
      const key=next.active==='keeper'?(isActor(draft)?'keeper':'key'):(isActor(draft)?'post':'letter');
      const sample=(await api('art-sample',{key})).doc;
      const automatic=await api('art-sample',{key:guide.active==='lead'?'post':'keeper'});
      for(const name of ['use','subject'])if(next[name]===automatic.doc.brief[name])next[name]=sample.brief[name];
      if(!await host.open((await api("art-apply",{doc:sample,direction:next})).doc))return false;
      sourceKey=key;await sync();await paint();return true
    }
    await apply(next);
    note('已切换角色设定。现有原画保留，可用角色原画岗位新建造型。');
    return true
  }
  async function apply(next){
    const result=await api('art-apply',{doc:draft,direction:next});
    await host.commit(result.doc);
    guide=result.doc.brief;draft=result.doc;loaded.clear();await paint()
  }
  function guideHelp(){
    modal('从要求到交付',
      '<p><strong>1　定项目</strong>　设定受众、用途、画风与四个主色。参考图只在本机提取颜色，不随模型请求发送。</p>'+
      '<p><strong>2　定角色</strong>　给每位角色一个能认出的剪影和标志物。切换设定不会擅自重画已有素材。</p>'+
      '<p><strong>3　选岗位</strong>　用不同岗位约束这次能改什么。模型只负责本次任务，生成结果可放弃、另存或采纳。生成的新角色与动画可以进入原编辑器微调。</p>'+
      (games?'<p><strong>4　关卡联调</strong>　放进地图，先关路线找主角，再用灰阶和九帧检查复查。把角色和地图组合保存为关卡，导出后按引擎说明运行。</p>':'')+
      '<p><strong>审稿</strong>　先看实寸缩略图、剪影和细节，再检查不同画幅或动作时刻。退修意见会进入下一次任务。带勾选的人工确认仅对当次内容有效。</p>'+
      '<p>工作岗位决定创作方式，不涉及账号权限。模型生成可能有偏差，结构、权属和最终风格仍需要人核对。</p>',[['知道了',()=>{},'primary']],520)
  }

  function settings(selected='work',newDirection=null,entry=null){
    const tmp=clone(newDirection||guide);
    let card=member(tmp);
    let page=selected;
    const header=()=>'<div class="switch settingsTabs">'+Object.entries({work:'项目要求',style:'色板与媒介',cast:'角色档案',rules:'范围与岗位'}).map(([k,n])=>'<button class="'+(page===k?'on':'')+'" data-setpage="'+k+'">'+n+'</button>').join('')+'</div><div id="setFields"></div>';
    function collect(){
      const g=k=>$(k)?.value.trim().replace(/\s+/g,' ');
      for(const name of ['title','use','subject','audience','product','medium','avoid','voice','constraints']){
        if($('b-'+name))tmp[name]=g('b-'+name)
      }
      for(const k of Object.keys(catalog.fields))if($('c-'+k))card[k]=g('c-'+k);
      if($('b-color0'))tmp.colors=tmp.colors.map((_,i)=>g('b-color'+i).toUpperCase());
      if($('roleNotes'))tmp.notes[$('jobNotesSelect').dataset.active]=g('roleNotes');
      if($('lockBoard'))tmp.locks=[...tmp.locks.filter(k=>games&&['words','composition'].includes(k)),...all('[data-lock]:checked').map(el=>el.dataset.lock)]
    }
    function draw(){
      const el=$('setFields'),castLocked=tmp.locks.includes('cast');
      all('[data-setpage]').forEach(b=>b.classList.toggle('on',b.dataset.setpage===page));
      if(page==='work'){
        el.innerHTML='<div class="two">'+input('b-title','项目名',tmp.title,36)+field('b-product','产品类型',catalog.products,tmp.product)+'</div>'+
          input('b-audience','给谁看',tmp.audience,96)+area('b-use','看完希望用户做什么',tmp.use,150)+area('b-subject','主体与动作，写清对象、姿态和道具',tmp.subject,180)+
          (games?'':input('b-voice','文案语气',tmp.voice,140))+'<p>这份设定可以跨岗位使用。每次出稿只提取与当前任务相关的字段。</p>'
      }
      if(page==='style'){
        const fixed=tmp.locks.includes('palette');
        el.innerHTML='<div class="mediaGrid">'+Object.entries(catalog.media).map(([k,m])=>'<button data-medium="'+k+'" class="'+(tmp.medium===k?'chosen':'')+'"><img src="/style-'+k+'.png" alt=""><span><b>'+m.name+'</b><small>'+mediaInfo[k]+'</small></span></button>').join('')+'</div>'+
          '<p>'+esc(catalog.media[tmp.medium].hint)+'</p>'+
          '<div id="colorFields">'+tmp.colors.map((v,i)=>'<label class="column"><span>'+['纸色','墨色','强调','辅色'][i]+'</span><input type="color" id="b-color'+i+'" value="'+v+'" '+(fixed?'disabled':'')+'><small>'+v+'</small></label>').join('')+'</div>'+
          '<div class="row">'+buttons('defaultsInk','undo','选用此媒介的推荐色','secondary')+buttons('getReference','image','从参考图提取四色','secondary')+'</div>'+
          '<p id="refResult">'+(fixed?'当前色板已锁定，在“范围与岗位”中解锁。':tmp.reference?'已提取本地参考色。仅保存色值与图像指纹。':'只在本机取色。更换媒介会调整笔触，颜色默认沿用当前项目。导入的位图不会被强制重绘。')+'</p>'+
          area('b-avoid','不能出现的元素或处理方式',tmp.avoid,220);
        all('[data-medium]').forEach(b=>b.onclick=()=>{collect();tmp.medium=b.dataset.medium;draw()});
        for(const el of all('#colorFields input'))el.oninput=()=>el.nextElementSibling.textContent=el.value.toUpperCase();
        $('defaultsInk').disabled=$('getReference').disabled=fixed;
        on('defaultsInk',()=>{collect();tmp.colors=clone(catalog.media[tmp.medium].colors);draw()});
        on('getReference',()=>{
          const f=document.createElement('input');f.type='file';f.accept='image/png,image/jpeg,image/webp';
          f.onchange=task(async()=>{
            if(!f.files.length)return;
            const ref=await api('art-palette',{image:await host.data(f.files[0])});
            if(!$('overlay').open||!$('setFields'))return;
            collect();tmp.reference=ref;tmp.colors=clone(ref.colors);draw()
          });f.click()
        })
      }
      if(page==='cast'){
        el.innerHTML='<div class="row"><select id="editMember" aria-label="当前角色">'+opts(Object.fromEntries(tmp.cast.map(c=>[c.id,c.name+' · '+c.id])),card.id)+'</select>'+
          buttons('plusPerson','plus','新角色','secondary')+buttons('copyPerson','copy','复制','secondary')+'</div>'+
          input('c-name','名字',card.name,20)+input('c-identity','职业与身份',card.identity,70)+
          ['outline','signature','acting','avoid'].map(k=>input('c-'+k,catalog.fields[k],card[k],catalog.limits[k])).join('')+
          '<p>'+(castLocked?'已锁定设定。请先到“范围与岗位”解除锁定。':'同一项目可以存 16 名角色。切换档案会改变下一次任务，现有素材只有在明确重画时才改变。')+'</p>';
        if(castLocked)all('button,select,input',el).forEach(b=>b.disabled=true);
        $('editMember').onchange=()=>{collect();tmp.active=$('editMember').value;card=member(tmp);draw()};
        const add=dupe=>{
          if(tmp.cast.length>=16)throw Error('最多 16 名角色');
          collect();
          const c=dupe?{...card}:{identity:'',outline:'',signature:'',acting:'',avoid:''};
          c.name=dupe?card.name.slice(0,16)+' 副本':'新角色';
          c.id='person'+crypto.randomUUID().replaceAll('-','').slice(0,10);
          tmp.cast.push(c);tmp.active=c.id;card=c;draw();$('c-name').focus();$('c-name').select()
        };
        on('plusPerson',()=>add(false));on('copyPerson',()=>add(true))
      }
      if(page==='rules'){
        el.innerHTML='<h3>保留哪些内容</h3><div id="lockBoard">'+Object.entries(catalog.locks).filter(([k])=>!games||!['words','composition'].includes(k)).map(([k,n])=>'<label><input type="checkbox" data-lock="'+k+'" '+(tmp.locks.includes(k)?'checked':'')+'>'+n+'</label>').join('')+'</div>'+
          '<p>针对模型生成和同一作品的版本提交。手工调整后仍可另存副本。主视觉锁定时，切换色板可能需要先解锁主图。</p>'+
          area('b-constraints','全项目补充限制',tmp.constraints,180)+field('jobNotesSelect','岗位',catalog.jobs,role)+
          area('roleNotes','只给这个岗位的额外要求',tmp.notes[role]||'',240,3);
        const pick=$('jobNotesSelect');pick.dataset.active=role;
        pick.onchange=()=>{collect();pick.dataset.active=pick.value;$('roleNotes').value=tmp.notes[pick.value]||''}
      }
    }
    const persist=async copyMode=>{
      collect();
      const clean=(await api('art-definition',{direction:tmp})).direction;
      let previous=entry||meta;
      if(copyMode)previous=null;
      const result=await api('save',{doc:clean,id:previous?.id,base:previous?.revision});
      meta=result;entry=result;
      note('设定已保存 · '+result.title+' v'+result.revision);
      return clean
    };
    modal('项目设定',header(),[
      ['下载设定',async()=>{collect();const d=(await api('art-definition',{direction:tmp})).direction;
        host.download(new Blob([JSON.stringify(d,null,2)],{type:'application/json'}),'Direction.mwbrief.json');$('problem').textContent='已生成设定文件';return false}],
      ['设定另存',async()=>{await persist(true);$('problem').textContent='已写入设定库，点击应用即可用于当前作品。';return false}],
      ['应用到当前作品',async()=>{collect();recordInput();const clean=(await api('art-definition',{direction:tmp})).direction;
        if(!visible())await open('director');await apply(clean);meta=entry||null;note('已应用设定 · '+clean.title)} ,'primary']
    ],738);
    all('[data-setpage]').forEach(b=>b.onclick=()=>{collect();page=b.dataset.setpage;draw()});
    draw()
  }
  async function book(){
    const {projects}=await api('list');
    const known=projects.filter(p=>p.kind==='direction'&&(!games||p.product==='game'));
    const options=Object.entries(catalog.presets).map(([key,v])=>'<button class="bookItem" data-base="'+key+'"><b>'+esc(v.title)+'</b><span>'+esc(catalog.media[v.medium].name)+' · '+v.cast.length+' 名角色</span><div>'+v.colors.map(c=>'<i style="background:'+c+'"></i>').join('')+'</div></button>').join('');
    const list=known.map(item=>'<button class="fileRow bookRow" data-brief="'+item.id+'"><b>'+esc(item.title)+'</b><span class="fill"></span>'+esc(item.active)+' · '+item.count+' 人 · v'+item.revision+icon('right')+'</button>').join('');
    modal('项目设定库','<p>选择后先核对，再应用到当前作品。此操作不会调用模型。</p><div class="bookGrid">'+options+'</div><h3>我的设定</h3>'+
      (list||'<p>暂无独立设定。编辑完可点“设定另存”，在其他作品中复用。</p>'),
      [['保存当前设定',async()=>{meta=await api('save',{doc:guide,id:meta?.id,base:meta?.revision});note('已保存设定 v'+meta.revision)},'primary']],650);
    all('[data-base]').forEach(b=>b.onclick=()=>settings('work',catalog.presets[b.dataset.base],null));
    all('[data-brief]').forEach(b=>b.onclick=task(async()=>{const r=await api('open',{id:b.dataset.brief});settings('work',r.doc,r.meta)}))
  }
  async function variants(){
    if(!isBoard(draft))return;
    if(!draft.brief)return settings();
    const locked=guide.locks.includes("composition");
    modal('构图对照','<p>同一主图、同一文案、同一色板。三种构图在本机排版，不调用模型。</p><div id="picks"></div>',[],1080);
    const r=await api('art-options',{doc:draft,view:format==='icon'?'web':format});
    if(!$('picks'))return;
    $('picks').innerHTML=r.options.map(v=>'<button data-pick="'+v.key+'" '+(locked?'disabled':'')+' class="option3 '+(v.key===draft.composition?'chosen':'')+'"><img alt="'+v.name+'" src="'+img(v.image)+'"><span>'+v.name+' '+(v.key===draft.composition?' · 当前':'')+'</span></button>').join('')+
      '<p>'+(locked?'构图已锁，解锁后可更换。':'点击采用一版。只换构图，图标将使用同一组分件。')+'</p>';
    all('[data-pick]').forEach(b=>b.onclick=task(async()=>{
      if(draft.composition===b.dataset.pick){$('overlay').close();return}
      const doc={...draft,composition:b.dataset.pick};await host.commit(doc);draft=doc;loaded.clear();
      $('overlay').close();await paint()
    }))
  }
  function payload(){
    const prompt=$('jobPrompt').value.trim();
    if(!prompt)throw Error('先写一句这次要做的事');
    if(blocked())throw Error(blocked());
    const item={role,scope,direction:guide,prompt,provider:$('roleProvider').value};
    item.modelName=host.cfg().models[item.provider];
    if((role==='animator'||scope==='repair')&&draft.boundMember&&draft.boundMember!==guide.active)return '所选档案和当前绑定不一致，请先切回原角色或打开正确原稿。';
    if(scope==='repair'&&!draft.drawing)return '请先打开带分件的矢量原稿。';
    if(scope==='repair')Object.assign(item,{doc:draft,layerId});
    if(role==='scene'&&isMap(draft)||['interface','illustrator'].includes(role)&&isBoard(draft)||role==='animator')item.doc=draft;
    if(role==='animator'&&isActor(draft)){
      let n=draft.clips.length+1;while(draft.clips.some(c=>c.name==='motion'+n))n++;
      item.clipName='motion'+n
    }
    return item
  }
  async function describe(){
    const item=payload(),plan=await api('art-plan',item);
    const f=plan.instructions;
    const list=[['岗位',f.role],['只做',scopeNames[f.scope]],['目标',f.use],['受众',f.audience],['要求',f.direction],['媒介',f.technique],['颜色',Object.values(f.inks).join(' ')],
      ['设定',f.cast?Object.values(f.cast).join(' · '):''],['语气',f.voice],['禁止',f.avoid.join(' · ')],['局部笔画',f.repair?f.repair.label+' · '+f.repair.marks.length+' 条，展开下方结构化要求核对坐标':''],['补充',f.constraint],['游戏画面提示',f.gameReadability],['岗位要求',f.custom],['返修',f.revision],['当前文案',f.current?Object.values(f.current).join(' / '):'']];
    modal('发送前核对',list.filter(([k,v])=>v).map(([name,v])=>'<div class="briefRow"><b>'+name+'</b><span>'+esc(v)+'</span></div>').join('')+
      '<p>'+esc(plan.removed.length?'已从本次要求移除泛化画质词 '+plan.removed.join('、'):'未检测到常见画质堆词。')+'</p>'+
      '<p>只会发送必要的文字与结构规则。动作还需要关节名称和父子结构。参考图不会随设定发出。以上为摘要，可展开查看结构化约束。</p>'+
      '<details><summary>结构化要求</summary><pre>'+esc(JSON.stringify(f,null,2))+'</pre></details>',[['返回修改',()=>true,'primary']],690)
  }
  async function run(replay=false){
    if(pending)return;
    const data=replay?{scope:'repair',doc:draft,provider:'recorded'}:payload();
    if(!replay&&!host.cfg().modelsEnabled[data.provider])throw Error('未检测到当前提供方，请切换模型');
    const extra=data.scope==='repair'?'另会发送所选部件的笔画坐标。':role==='animator'?'另会使用必要的骨骼结构。':'';
    if(data.provider==='codex'&&!confirm('使用当前 Codex 订阅发送本次项目要求和必要文字？'+extra+'不发送参考图片。'))return;
    data.confirmCloud=data.provider==='codex';
    recordInput();
    const started=performance.now(),baseline=host.seq(),original=draft;
    busy(true);status('正在出稿…');
    const t=setInterval(()=>status('正在出稿 · '+Math.floor((performance.now()-started)/1000)+' 秒'),500);
    try{
      const r=await api(replay?'art-demo':'art-run',data);
      if(host.seq()!==baseline||!visible()){
        const saved=await api('save',{doc:r.doc});note('创作期间原稿有变，结果已独立保存 '+saved.id);return
      }
      const next=r.doc;
      const clip=r.info.clip;
      const candidate=await api('art-preview',{doc:next,view:format,clip:clip||host.clip(),position:clip?.45:isActor(next)?.15:.37});
      const label=r.info.role==='animator'?'新增 '+(clip||'动作'):'仅生成所选范围';
      const media=matte(next),part=r.info.proof;
      const zoom=part?'<div class="repairZoom"><p>只改「'+esc(part.label)+'」 · 笔画 '+part.counts.join(' → ')+' · 其余 '+part.kept+' 层保持不变</p><div class="draftCompare">'+
        part.images.map((v,i)=>'<img src="'+img(v)+'" style="background:'+media+'" alt="'+(i?'修改后':'修改前')+'的部件">').join('')+'</div></div>':'';
      const reviewImages=isActor(next)&&role==='animator'?(await api('art-check',{doc:{...next,clips:[next.clips.at(-1)]}})).previews.poses:[];
      const isNew=data.scope==='actor'||next.format!==original.format;
      const labels=[['放弃候选',()=>true],['只存到作品库',async()=>{const m=await api('save',{doc:next});note('候选已另存 · '+m.title)}],
        [isNew?'作为新作打开':'采用并继续',async()=>{
          if(host.seq()!==baseline)throw Error('原作已变动，请将候选另存')
          if(isNew){
            const saved=await api('save',{doc:next});
            $('overlay').close();
            const ok=await host.open(next,saved);
            if(!ok){note('原作已保留，新稿在作品库中。');return}
          }else await host.commit(next,clip);
          sourceKey='';loaded.clear();await sync();await paint();
          if(clip){await edit();host.play(clip)}
        },'primary']];
      modal('候选预览 · '+scopeNames[data.scope],'<p>'+(replay?'本机回放 · 本次不消耗额度　':'')+esc(label)+'　'+esc(r.info.model)+' · '+r.info.elapsed+' 秒　原稿尚未替换。</p>'+zoom+
        '<div class="draftCompare"><img alt="原稿" style="background:'+matte(original)+'" src="'+previewUrl+'"><img alt="候选稿" src="'+img(candidate.image)+'" style="background:'+media+'"></div>'+
        '<div class="compareLabels"><span>原稿</span><span>候选稿</span></div>'+
        (reviewImages.length?'<div class="strips">'+reviewImages.map(v=>'<img src="'+img(v)+'" alt="动作采样" style="background:'+media+'">').join('')+'</div>':'')+
        (r.info.warnings?.length?'<p class="bad">'+esc(r.info.warnings.join('，'))+'</p>':''),labels,980);
      status('候选已生成。采用后可继续修改。')
    }catch(err){status(err.message,true)}
    finally{clearInterval(t);busy(false)}
  }

  function zoomPreview(url){
    if(!url)return;
    modal('原尺寸检查','<p>拖动滚动条检查轮廓、交接处和小字。下方切换不同背景。</p>'+
      '<div class="row"><button id="lightPlate">浅色底</button><button id="darkPlate">深色底</button><button id="flipPlate">左右翻转检查</button></div>'+
      '<div id="imagePlate"><img alt="作品原尺寸" src="'+url+'"></div>',[],1100);
    on('lightPlate',()=>$('imagePlate').style.background='#fbf8ef');
    on('darkPlate',()=>$('imagePlate').style.background='#1b2532');
    on('flipPlate',()=>$('imagePlate').classList.toggle('flip'))
  }
  async function probeContact(){
    if(!isActor(draft))return;
    const source=draft,seq=host.seq();
    const names=Object.fromEntries(source.bones.map(b=>[b.id,(b.label||b.id)+(b.label?' · '+b.id:'')]));
    const clips=Object.fromEntries(source.clips.map(c=>[c.name,c.name+' · '+c.duration+' 秒']));
    const joint=['wrenchArm','letter','key'].find(k=>names[k])||source.bones.find(b=>b.role==='prop')?.id||source.bones.at(-1).id;
    const relative=joint==='wrenchArm'&&names.lamp?'lamp':joint==='letter'&&names.head?'head':'';
    let k=0,proposal=null;
    function args(){
      const value=v=>Number($(v).value||0);
      return {doc:source,clip:$('pinClip').value,joint:$('pinJoint').value,relative:$('pinBase').value,
        x:value('pinX'),y:value('pinY'),start:value('pinFrom')/100,end:value('pinTo')/100}
    }
    function lineChart(values){
      const peak=Math.max(1,...values);
      const d=values.map((v,i)=>(i?'L':'M')+(i/(values.length-1)*596).toFixed(1)+' '+(63-58*v/peak).toFixed(2)).join(' ');
      return '<svg viewBox="0 0 600 70" width="100%" role="img" aria-label="接触点偏移曲线"><path d="M0 63H600" stroke="#48524d"/><path fill="none" stroke="#c6e9ce" stroke-width="2" d="'+d+'"/></svg>'
    }
    async function measure(){
      const run=++k,query=args();
      $('problem').textContent='';$('pinResult').textContent='计算中…';$('pinPreview').replaceChildren();proposal=null;
      $('pinMake').disabled=true;$('pinSave').disabled=true;$('pinSave').hidden=true;
      const r=await api('art-contact',query);
      if(run!==k||!$('pinResult'))return;
      const whole=r.start===0&&r.end===1;
      $('pinResult').innerHTML='<div class="pinStats"><b>最大偏移 '+r.maxOffset.toFixed(3)+' px</b><span>峰值 '+r.peakSeconds.toFixed(3)+' 秒</span><span>均方根 '+r.rms.toFixed(3)+' px</span></div>'+lineChart(r.offsets)+
        '<p>按 '+r.samples+' 个时刻检查。'+(!whole?'局部接触请到动作编辑器微调。':r.maxOffset<=.01?'所选点已经稳定。':'如整段都要保持接触，可以预览位置修正。')+'</p>';
      $('pinMake').disabled=!whole||r.maxOffset<=.01
    }
    const integer=(id,name,value,lo,hi)=>'<label class="column">'+name+'<input type="number" min="'+lo+'" max="'+hi+'" step="any" value="'+value+'" id="'+id+'"></label>';
    modal('检查接触点',
       '<p>选择一个需要保持稳定的点。例如扳手的轴心相对灯座，或脚底相对地面。以区间起始位置为准，单位为骨架像素。</p>'+
       '<div id="probeFields"><div class="two">'+field('pinClip','动作',clips,$('reviewClip')?.value||host.clip())+field('pinJoint','接触点所在骨骼',names,joint)+'</div>'+
       '<div class="two">'+field('pinBase','参照系',{'':'场景固定点',...names},relative)+'<div class="two">'+integer('pinX','局部 X',0,-2048,2048)+integer('pinY','局部 Y',0,-2048,2048)+'</div></div>'+
       '<div class="two">'+integer('pinFrom','起始进度 %',0,0,100)+integer('pinTo','结束进度 %',100,0,100)+'</div></div>'+
       '<div id="pinResult" role="status"></div><div id="pinPreview"></div>'+
       '<p>默认点是骨骼轴心，局部坐标向右、向上为正。若接触位置选错，或本来就要离地，偏移量不能用来判定穿帮。整段修正只移动所选关节，请复核肩肘和相邻部件。</p>'+
       '<div class="row">'+buttons('pinMake','adjust','预览整段固定','secondary')+buttons('pinSave','save','另存修正版','primary')+'</div>',[],665);
    for(const field of all('#probeFields select,#probeFields input'))field.onchange=task(measure);
    on('pinMake',async()=>{
      const run=++k;
      const res=await api('art-pin',args());
      if(run!==k||!$('pinResult'))return;
      const info=await api('art-check',{doc:res.doc,clip:res.after.clip});
      if(run!==k||!$('pinResult'))return;
      proposal=res.doc;
      $('pinPreview').innerHTML='<p>新增 '+esc(res.after.clip)+'　固定后最大偏移 '+res.after.maxOffset.toFixed(3)+' px。原动作保留。</p>'+
        '<div class="strips">'+info.previews.poses.map((v,i)=>'<img style="background:'+matte(res.doc)+'" alt="修正后姿势 '+(i+1)+'" src="'+img(v)+'">').join('')+'</div>';
      $('pinSave').hidden=false;$('pinSave').disabled=false
    });
    on('pinSave',async()=>{
      if(!proposal||seq!==host.seq())throw Error('原角色有变化，请重新检查');
      $('pinSave').disabled=true;
      try{const saved=await api('save',{doc:proposal});$('overlay').close();note('修正版已另存 · '+saved.title+' · '+saved.clips.at(-1))}
      finally{if($('pinSave'))$('pinSave').disabled=false}
    });
    await measure()
  }
  async function gallery(){
    const current=token,base=host.seq();
    const items=(await api('list')).projects.filter(p=>p.kind==='character');
    if(current!==token||!visible())return;
    if(!items.length){
      modal('角色原稿库','<p>先打开一份角色稿并点顶部「保存」，就能在这里复用。已保存的角色可以换动作、挑姿势或放进地图。</p>',
        [['返回',()=>true],['从角色原画开始',async()=>{role='character';scope='actor';await paint()},'primary']],520);return
    }
    const d=guide;
    const same=v=>v.direction===d.title;
    const rank=v=>same(v)?v.member===d.active?0:1:2;
    items.sort((a,b)=>rank(a)-rank(b));
    const options=Object.fromEntries(items.map((v,i)=>[i,(same(v)?'本项目':v.direction||'未设项目')+' · '+v.title+' · v'+v.revision+' · '+v.id.slice(-5)]));
    const attach=isBoard(draft)&&draft.brief&&!guide.locks.includes('art');
    const body=field('castArt','选择已保存的角色',options,0)+
      '<div class="reuseGrid"><div id="reusePhoto"><img id="reuseImage" alt="所选动作姿势"></div><div><div id="assetPose"></div>'+
      '<label class="column"><span>动作位置　<output id="poseValue">0%</output></span><input type="range" min="0" max="100" value="0" id="poseIndex"></label>'+
      '<p id="assetDesc"></p><p>'+(attach?'放到当前画板只替换主图。文案、构图、角色档案和按钮保持原样。':games?'打开角色后，选择「关卡联调」即可和地图一起预演。':'打开原稿可接着编辑。要复用到画板，先进入带项目设定的画板，确认主图已解锁。')+
      '</p><p>从存档读取真实分件和动作，全程在本机完成。</p></div></div>';
    const selected=()=>items[Number($('castArt').value)];
    function req(){
      const chosen=selected();
      return {actor:chosen.id,revision:chosen.revision,clip:$('assetClip').value,position:Number($('poseIndex').value)/100}
    }
    const openActor=async()=>{
      const {actor:id,revision}=req();
      const result=await api('open',{id,revision});
      if(!await host.open(result.doc,result.meta))return false;
      sourceKey='';role='animator';scope='keys';meta=null;loaded.clear();
      await sync();await paint()
    };
    const setArt=async()=>{
      if(base!==host.seq())throw Error('画板有改动，请重新选择');
      const {doc}=await api('art-place',{doc:draft,...req()});
      if(base!==host.seq())throw Error('画板有改动，请重新选择');
      await host.commit(doc);
      sourceKey='';loaded.clear();await sync();await paint();note('已使用所选姿势，原角色与动画没有改变。')
    };
    const actions=[['打开角色原稿',openActor,attach?'secondary':'primary']];
    if(attach)actions.push(['用作当前主图',setArt,'primary']);
    modal('角色原稿库',body,actions,770);
    let tick=0,delay;
    async function updatePose(){
      const turn=++tick;
      const photo=$('reuseImage');
      if(!photo)return;
      photo.style.opacity='.5';
      const r=await api('art-frame',req());
      if(turn!==tick||!$('reuseImage'))return;
      photo.parentElement.style.background=r.ground==='dark'?'#17222D':r.ground==='light'?'#FAF7F0':r.paper;
      photo.src=img(r.image);photo.style.opacity='1'
    }
    async function updateActor(){
      const item=selected();clearTimeout(delay);
      $('assetPose').innerHTML=field('assetClip','动作片段',Object.fromEntries(item.clips.map(c=>[c,c])),item.clips[0]);
      $('assetDesc').textContent=(item.character||item.title)+' · '+item.bones+' 根骨骼 · '+item.clips.length+' 段动作';
      $('assetClip').onchange=task(updatePose);
      await updatePose()
    }
    $('poseIndex').oninput=()=>{
      $('poseValue').textContent=$('poseIndex').value+'%';
      clearTimeout(delay);delay=setTimeout(task(updatePose),150)
    };
    $('castArt').onchange=task(updateActor);await updateActor()
  }
  async function compareWork(){
    const id=token;
    const saved=(await api('list')).projects.filter(p=>p.kind===host.kind());
    if(!visible()||token!==id)return;
    if(!saved.length)throw Error('请先保存一份同类型作品作为对照，再打开候选稿。');
    const options=Object.fromEntries(saved.map((p,i)=>[i,p.title+' · v'+p.revision+' · '+p.id.slice(-5)]));
    modal('制作盲选页',
      '<p>从作品库选一份对照稿，与当前稿随机换位。先选再揭晓，未保存的当前稿也可参加。</p>'+
      field('baseArt','对照作品',options,'0')+'<div class="two"><div id="baseRev"></div>'+
      (isBoard(draft)?field('pairView','对照画幅',{web:'网页',app:'手机',poster:'海报',icon:'图标'},format):isMap(draft)?'':field('pairGround','统一底色',{paper:'对照稿纸色',dark:'深色底',light:'浅色底'},'paper'))+'</div>'+
      (isActor(draft)?'<div class="two"><div id="basePose"></div>'+field('pickPose','当前稿动作',Object.fromEntries(draft.clips.map(c=>[c.name,c.name])),host.clip())+'</div>':'')+
      area('pairTask','给看稿人的问题','哪一稿更适合实际使用？',130,2)+
      '<p>生成一个离线 HTML 文件，仅含画面、问题和揭晓所需的版本顺序。请核对画面里的文字与素材可否分享。' +
      (isActor(draft)||host.kind()==='surface'?'双方各取五个进度点，不比较时长。':'')+'</p>',
      [['取消',()=>true],['生成本地看稿页',async()=>{
        const other=saved[Number($('baseArt').value)];
        const data=await api('art-pair',{doc:draft,task:$('pairTask').value.trim(),other:other.id,revision:Number($('otherRev').value),
          view:$('pairView')?.value,ground:$('pairGround')?.value,clip:$('pickPose')?.value,otherClip:$('otherPose')?.value},true);
        host.download(new Blob([data],{type:'text/html'}),'盲选看稿.html')
      },'primary']],610);
    let tick=0;
    const choose=async()=>{
      if(!isActor(draft))return;
      const turn=++tick;
      const {doc}=await api('open',{id:saved[Number($('baseArt').value)].id,revision:Number($('otherRev').value)});
      if(turn!==tick||!$('basePose'))return;
      $('basePose').innerHTML=field('otherPose','对照稿动作',Object.fromEntries(doc.clips.map(c=>[c.name,c.name])),doc.clips[0].name)
    };
    const refresh=()=>{
      const {revision}=saved[Number($('baseArt').value)];
      $('baseRev').innerHTML=field('otherRev','版本',Object.fromEntries(Array.from({length:Math.min(revision,300)},(_,i)=>[revision-i,'v'+(revision-i)])),revision);
      $('otherRev').onchange=task(choose);return choose()
    };
    $('baseArt').onchange=task(refresh);await refresh()
  }
  async function contrastProof(ground){
    const original=draft,id=token;
    const {doc,stats}=await api('art-ground',{doc:draft,ground});
    if(token!==id||!visible())return;
    const r=await api('art-original',{doc});
    const a=await api('art-original',{doc:original});
    if(token!==id||!visible())return;
    const percent=n=>(100*n).toFixed(1)+'%';
    const proof=(v,label)=>'<img alt="'+label+'" style="background:'+stats.ground+'" src="'+img(v.image)+'">';
    modal('底色适配 · 独立副本','<p>在 '+stats.ground+' 底色下比较。只改一个色位，保留骨架、笔画、原动作。</p>'+
      '<div class="draftCompare">'+proof(a,'原稿')+proof(r,'换墨后')+'</div><div class="compareLabels"><span>原稿 '+stats.original+'</span><span>适配稿 '+stats.ink+'</span></div>'+
      '<p>边缘对比低于 1.7∶1 的采样点由 '+percent(stats.before)+' 变为 '+percent(stats.after)+'。请核对身份色与细节，这个比例只反映画面边缘。</p>',
      [['保留原稿',()=>true],['另存适配稿',async()=>{const m=await api('save',{doc});note('已存入作品库 · '+m.title+'，当前原稿未变。')},'primary']],850)
  }
  async function inspect(id){
    const clip=isActor(draft)&&draft.clips.some(c=>c.name===proofClip)?proofClip:host.clip();
    const result=await api('art-check',{doc:draft,clip});
    if(!visible()||id!==token||!$('inspection'))return;
    qa=result;
    const v=result.previews;
    $('inspection').innerHTML='<div class="matteGrid"><figure><img src="'+img(v.light)+'" alt="浅底"><figcaption>浅色底</figcaption></figure><figure><img src="'+img(v.dark)+'" alt="深底"><figcaption>深色底</figcaption></figure></div>'+
      '<div class="smallGrid"><figure><img src="'+img(v.mask)+'" alt="剪影"><figcaption>剪影</figcaption></figure><figure><img width="48" height="48" src="'+img(v.small)+'" alt="实寸"><figcaption>主体 48 px</figcaption></figure>'+
      (v.icon48?'<figure><img width="48" height="48" src="'+img(v.icon48)+'" alt="最终图标"><figcaption>图标 48 px</figcaption></figure>':'')+
      buttons('nativeView','search',isBoard(draft)?'主图原尺寸':'原尺寸检查','secondary')+(isBoard(draft)?buttons('nativeBoard','search','画板原尺寸','secondary'):'')+'</div>'+
      (isActor(draft)?'<div class="clipRow">'+field('reviewClip','采样片段',Object.fromEntries(draft.clips.map(c=>[c.name,c.name+' · '+c.duration+' 秒'])),result.stats.selectedClip)+'<span>0%　22%　45%　72%　100%</span></div>':'')+
      (v.poses.length?'<div class="strips">'+v.poses.map((v,i)=>'<img alt="片段采样 '+i+'" src="'+img(v)+'" style="background:'+matte(draft)+'">').join('')+'</div>':'');
    const canAdapt=isActor(draft)&&draft.drawing&&!guide.locks.some(k=>['art','palette'].includes(k))&&!result.rows.some(v=>v.code==='ref');
    const ground=canAdapt&&['dark','light'].find(v=>result.stats[v+'LowEdge']>.45);
    const prev=draft.signoff;
    const checked=result.status==='approved'?prev.checked:[];
    $('reviewContent').innerHTML='<div class="reviewState">'+esc(phaseNames[result.status])+' · '+result.errors+' 项明确错误 · '+result.warnings+' 项风险 · '+result.notes+' 项提示</div>'+
      '<p>规则只检查可测问题，不能替你判断好不好看。</p><div class="reviewRows">'+result.rows.map(v=>
      '<details class="issue '+v.severity+'" '+(['error','warn'].includes(v.severity)?'open':'')+'><summary>'+esc(v.title)+'</summary><p>'+esc(v.detail)+' '+esc(v.fix)+'</p></details>').join('')+
      '</div>'+(ground?buttons('contrastProof','adjust','试做'+(ground==='dark'?'深':'浅')+'底适配稿','secondary wide'):'')+'<h3>人工核对</h3>'+Object.entries(result.checks).map(([k,label])=>'<label class="approval"><input data-confirm="'+k+'" type="checkbox" '+(checked.includes(k)?'checked':'')+'><span>'+esc(label)+'</span></label>').join('')+
      area('reviewNote','审稿意见 · 退修后带到下一次任务',notes.get(result.hash)??prev?.note??'',280,3)+
      '<div class="row">'+buttons('revise','undo','退修','secondary')+buttons('signOff','ok','确认本版','primary')+'</div>'+
      buttons('blindPair','layer','制作两稿盲选页','wide secondary')+
      buttons('reviewZip','export','导出内部审稿包','wide secondary')+'<p>含全项目设定和审稿意见，只保存在本机。普通导出仍可生成草稿。</p>';
    $('reviewNote').oninput=ev=>{if(notes.size>32)notes.delete(notes.keys().next().value);notes.set(result.hash,ev.target.value)};
    const lockCheck=()=>{$('signOff').disabled=result.errors>0||all('[data-confirm]:checked').length!==Object.keys(result.checks).length};
    all('[data-confirm]').forEach(b=>b.onchange=lockCheck);lockCheck();
    if($('reviewClip'))$('reviewClip').onchange=task(async()=>{
      const text=$('reviewNote').value,selected=all('[data-confirm]:checked').map(b=>b.dataset.confirm);
      proofClip=$('reviewClip').value;
      const turn=++token;await inspect(turn);
      if(turn===token&&$('reviewNote')){
        $('reviewNote').value=text;
        all('[data-confirm]').forEach(el=>{el.checked=selected.includes(el.dataset.confirm);el.dispatchEvent(new Event('change'))})
      }
    });
    on('nativeBoard',async()=>zoomPreview(img((await api('art-original',{doc:draft,view:format})).image)));
    on('blindPair',compareWork);
    on('contrastProof',()=>contrastProof(ground));
    on('nativeView',async()=>zoomPreview(img((await api('art-original',{doc:draft})).image)));
    on('signOff',()=>decision('approved'));on('revise',()=>decision('revise'));
    on('reviewZip',async()=>{const data=await api('art-packet',{doc:draft,clip:result.stats.selectedClip},true);host.download(data,draft.name+'-review.zip')});
    $('stageStatus').textContent=phaseNames[result.status]+' · 当前内容 '+result.hash.slice(0,10);
    $('room').dataset.ready='true'
  }
  async function decision(state){
    const noteText=$('reviewNote').value.trim();
    if(state==='revise'&&!noteText)throw Error('请告诉下一位岗位哪里需要修改');
    const sign=await api('art-review',{doc:draft,state,hash:qa.hash,note:noteText,checked:all('[data-confirm]:checked').map(b=>b.dataset.confirm)});
    await host.commit(sign.doc);
    draft=sign.doc;await host.save();notes.delete(qa.hash);await paint();
    note(state==='approved'?'已记录本版人工确认，改稿后需复审。':'退修意见已保存。请切换岗位继续。')
  }
  async function planFromFile(direction,item){
    if(!visible())await open('director');
    settings('work',direction,item)
  }
  function toDraft(){
    sourceKey='';meta=null;loaded.clear();texts.clear()
  }
  function fresh(){
    if(visible())return sync().then(paint)
  }
  return {open,visible,leave,settings,guideHelp,planFromFile,toDraft,fresh,pending:()=>pending,
          caption:()=>role,book,variants}
}
