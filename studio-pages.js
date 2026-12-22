'use strict';
const byId=id=>document.getElementById(id);
const pane=document.createElement('dialog');pane.className='viewer';
pane.innerHTML='<div class="line"><span></span><button type="button">关闭</button></div><img alt="">';
document.body.append(pane);
pane.querySelector('button').onclick=()=>pane.close();
for(const shot of document.querySelectorAll('figure img[data-zoom]')){
 shot.classList.add('clickable');shot.tabIndex=0;shot.setAttribute('role','button');
 const view=()=>{
  pane.querySelector('img').src=shot.getAttribute('src');pane.querySelector('img').alt=shot.alt;
  pane.querySelector('span').textContent=shot.alt;pane.showModal()
 };
 shot.addEventListener('click',view);shot.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();view()}})
}
for(const b of document.querySelectorAll('button[data-key]'))b.addEventListener('click',()=>{
 document.querySelectorAll('button[data-key]').forEach(v=>v.setAttribute('aria-pressed',String(b===v)));
 const key=b.dataset.key;
 for(const state of ['classic','new']){
  const img=byId(state);img.src='blind/'+key+'-'+state+'.png';img.alt=b.textContent+(state==='classic'?' · 经典版构图':' · 新版构图')
 }
});
const movie=byId('film');
if(movie&&!matchMedia('(prefers-reduced-motion: reduce)').matches)movie.play().catch(()=>{});
