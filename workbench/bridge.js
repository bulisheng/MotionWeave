
// Same-origin host controls for the existing editor. User input stays inside its project.
if (window.parent!==window) {
  let previous='';
  const notifyParent=()=>{
    if(!p||!$('studio').dataset.ready)return;
    const now=[uid,p.title,dirty,busy].join('|');
    if(now!==previous){
      previous=now;
      parent.postMessage({mw:'changed',title:p.title,dirty,busy,revision:uid},location.origin)
    }
  };
  setInterval(notifyParent,280);
  window.addEventListener('message',async e=>{
    if(e.origin!==location.origin||e.source!==window.parent||!e.data?.cmd)return;
    const {cmd,seq,data}=e.data;
    try{
      if(!p||busy)throw Error('角色编辑器尚在载入或正在生成');
      if(cmd==='load'){
        await loadProject(data.doc,false,data.clip);
        undo.length=0;redo.length=0;dirty=false;uid++;clearTimeout(autoTimer);refresh(true)
      }
      if(cmd==='commit'){
        await loadProject(data.doc,true,data.clip);
        clearTimeout(autoTimer);refresh(true)
      }
      if(cmd==='fit')refresh(true);
      if(cmd==='saved'){dirty=false;$('saveState').textContent='已写入作品库'}
      if(cmd==='samples')$('samples').click();
      if(cmd==='import')$('file').click();
      if(cmd==='play'){if(data?.clip&&p.clips.some(c=>c.name===data.clip))changeClip(data.clip);if(!playing)start()}
      if(cmd==='pause')pause();
      if(cmd==='seek')seek(clamp(data.position||0,0,1)*current().duration);
      if(cmd==='stop')pause();
      if(cmd==='export')await exportZip();
      if(cmd==='gif')await previewGif();
      const result=cmd==='get'?{doc:p,clip:clipId,position:time/current().duration,dirty}:{ok:true};
      parent.postMessage({mw:'response',seq,result},location.origin);
      notifyParent()
    }catch(err){parent.postMessage({mw:'response',seq,error:err.message},location.origin)}
  })
}
