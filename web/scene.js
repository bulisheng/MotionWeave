export const neutral={x:0,y:0,r:0,sx:1,sy:1};
export const clamp=(n,a,b)=>Math.min(b,Math.max(a,n));
export const rounded=(n,p=5)=>Number(n.toFixed(p));
export const group=(arr,id)=>arr.find(o=>o.id===id);
export const $=id=>document.getElementById(id);
export const qsa=(s,el=document)=>Array.from(el.querySelectorAll(s));
export function sample(frames,t){
  if(!frames?.length)return neutral;
  const last=frames.length-1;
  if(t<=frames[0].t)return frames[0];
  if(t>=frames[last].t)return frames[last];
  let lo=0,hi=last;
  while(hi-lo>1){let m=(lo+hi)>>1;if(frames[m].t<t)lo=m;else hi=m}
  const a=frames[lo],b=frames[hi],u=(t-a.t)/(b.t-a.t),out={};
  for(const k in neutral)out[k]=a[k]*(1-u)+b[k]*u;
  return out
}
export const rest=(p,c,t=0)=>{
  let matrices=new Map([['',new DOMMatrix()]]);
  for(let b of p.bones){
    let f=sample(c?.tracks[b.id],t);
    matrices.set(b.id,matrices.get(b.parent).translate(b.x+f.x,b.y+f.y).rotate(b.r+f.r).scale(b.sx*f.sx,b.sy*f.sy));
  }
  return matrices
};
export const place=(world,part)=>world.get(part.bone).translate(part.x,part.y).rotate(part.r);
export function box(p,c){
  let left=Infinity,top=-Infinity,right=-Infinity,bottom=Infinity;
  const times=new Set([0]);
  if(c){
    for(let i=1;i<=36;i++)times.add(i*c.duration/36);
    for(const list of Object.values(c.tracks))for(const k of list)if(times.size<256)times.add(k.t);
  }
  for(let t of times){
    const w=rest(p,c,t);
    for(let o of p.parts){
      let m=place(w,o), dx=(Math.abs(m.a)*o.w+Math.abs(m.c)*o.h)/2,dy=(Math.abs(m.b)*o.w+Math.abs(m.d)*o.h)/2;
      left=Math.min(left,m.e-dx);right=Math.max(right,m.e+dx);bottom=Math.min(bottom,m.f-dy);top=Math.max(top,m.f+dy)
    }
  }
  return {cx:(left+right)/2,cy:(bottom+top)/2,w:right-left,h:top-bottom}
}
const cache=new Map();
export async function images(p){
  const map=new Map(),alive=new Set();
  await Promise.all(p.parts.map(async o=>{
    let im=cache.get(o.image);
    if(!im){im=new Image();im.src='data:image/png;base64,'+o.image;cache.set(o.image,im)}
    alive.add(o.image);
    await im.decode();map.set(o.id,im)
  }));
  if(cache.size>180)for(let key of cache.keys())if(!alive.has(key))cache.delete(key);
  return map
}
export function paint(ctx,p,assets,w,view,opacity=1){
  ctx.save();ctx.globalAlpha=opacity;
  for(let part of p.parts){
    const m=view.multiply(place(w,part)).scale(1,-1);
    ctx.setTransform(m);
    const tex=assets.get(part.id);
    if(tex)ctx.drawImage(tex,-part.w/2,-part.h/2,part.w,part.h)
  }
  ctx.restore()
}
export function frame(canvas,p,assets,c,t,rect=null,back='#171a25'){
  let ctx=canvas.getContext('2d'),w=canvas.width,h=canvas.height;
  const b=rect||box(p,c), scale=Math.min(w/Math.max(1,b.w),h/Math.max(1,b.h))*.88;
  const view=new DOMMatrix().translate(w/2,h/2).scale(scale,-scale).translate(-b.cx,-b.cy);
  ctx.resetTransform();ctx.clearRect(0,0,w,h);
  if(back){ctx.fillStyle=back;ctx.fillRect(0,0,w,h)}
  paint(ctx,p,assets,rest(p,c,t),view)
}
export function fitCanvas(el,w=el.clientWidth,h=el.clientHeight){
  const k=Math.min(window.devicePixelRatio||1,2);
  if(el.width!==Math.round(k*w)||el.height!==Math.round(k*h)){el.width=Math.round(k*w);el.height=Math.round(k*h)}
  const ctx=el.getContext('2d');ctx.setTransform(k,0,0,k,0,0);return [ctx,k]
}
const dot=(ctx,x,y,r,fill,edge,lw=1)=>{
  ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fillStyle=fill;ctx.fill();
  if(edge){ctx.lineWidth=lw;ctx.strokeStyle=edge;ctx.stroke()}
};
function line(ctx,x,y,x2,y2,color,width=1){
  ctx.strokeStyle=color;ctx.lineWidth=width;ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(x2,y2);ctx.stroke()
}
export class Viewport{
  constructor(canvas){this.canvas=canvas;this.zoom=1;this.ox=0;this.oy=0;this.rect=null;this.grid=true;this.bones=true;this.onion=false}
  fit(p,c){this.rect=box(p,c);this.zoom=1;this.ox=0;this.oy=0}
  scaleBy(q,x=0,y=0){
    let z=clamp(this.zoom*q,.12,8), f=z/this.zoom;
    this.ox=x+(this.ox-x)*f;this.oy=y+(this.oy-y)*f;this.zoom=z
  }
  draw(p,assets,c,t,id,playing,tool){
    const canvas=this.canvas,w=canvas.clientWidth,h=canvas.clientHeight;
    if(!this.rect||w<5||h<5)return;
    const [ctx,dpr]=fitCanvas(canvas),b=this.rect;
    const s=Math.min((w-80)/Math.max(1,b.w),(h-78)/Math.max(1,b.h))*this.zoom;
    const mat=new DOMMatrix().translate(w*.5+this.ox,h*.5+this.oy).scale(s,-s).translate(-b.cx,-b.cy);
    const renderMat=new DOMMatrix().scale(dpr).multiply(mat),world=rest(p,c,t);
    this.matrix=mat;this.world=world;
    const gradient=ctx.createRadialGradient(w/2,h*.45,10,w/2,h*.45,Math.max(w,h)*.68);
    gradient.addColorStop(0,'#222734');gradient.addColorStop(.65,'#181b26');gradient.addColorStop(1,'#131621');
    ctx.fillStyle=gradient;ctx.fillRect(0,0,w,h);
    if(this.grid){
      let step=24*s;while(step<18)step*=2;while(step>39)step/=2;
      ctx.fillStyle='#acb6de24';
      for(let x=mat.e%step;x<w;x+=step)for(let y=mat.f%step;y<h;y+=step)ctx.fillRect(x-.68,y-.68,1.35,1.35);
      ctx.setLineDash([4,5]);line(ctx,mat.e,0,mat.e,h,'#7ddbcf31');line(ctx,0,mat.f,w,mat.f,'#cc89ad42');ctx.setLineDash([])
    }
    if(!playing&&this.onion&&c){
      for(const d of [-.085,.085])paint(ctx,p,assets,rest(p,c,clamp(t+d,0,c.duration)),renderMat,.18)
    }
    paint(ctx,p,assets,world,renderMat);
    const screen=new Map();this.screen=screen;
    for(let [name,m] of world)screen.set(name,mat.transformPoint({x:m.e,y:m.f}));
    if(!playing&&(this.bones||!c)){
      for(let b of p.bones){
        if(!b.parent||b.parent==='root')continue;
        let a=screen.get(b.parent),e=screen.get(b.id),dx=e.x-a.x,dy=e.y-a.y,len=Math.hypot(dx,dy);
        if(len<4)continue;
        const selected=b.id===id,near=b.parent===id;
        ctx.save();ctx.translate(a.x,a.y);ctx.rotate(Math.atan2(dy,dx));
        let r=clamp(len*.07,2.8,5.5);
        ctx.beginPath();ctx.moveTo(0,0);ctx.lineTo(r*2.3,-r);ctx.lineTo(len,0);ctx.lineTo(r*2.3,r);ctx.closePath();
        ctx.fillStyle=selected?'#6cf6d7c9':near?'#9ee0ed84':'#afa1ff62';
        ctx.strokeStyle=selected?'#0b8e83':near?'#254f6c97':'#665e98ab';ctx.lineWidth=1;ctx.fill();ctx.stroke();ctx.restore()
      }
      for(let b of p.bones){
        let q=screen.get(b.id);if(b.id!==id)dot(ctx,q.x,q.y,3.7,'#e8e7ff','#453875',1.6)
      }
    }
    if(!playing&&(this.bones||!c||this.dragging)){
      const pt=screen.get(id);
      if(pt){
        const {x,y}=pt;
        if(tool==='rotate'){
          const r=clamp(49*this.zoom,28,74);
          dot(ctx,x,y,r,'#5af2d208','#6bf0d2b0',1.3);
          dot(ctx,x+r,y,4,'#6ef7d8','#123b48',1.5)
        }else{
          line(ctx,x-17,y,x+17,y,'#5affe0',1.5);line(ctx,x,y-17,x,y+17,'#5affe0',1.5)
        }
        dot(ctx,x,y,6.4,'#0f3438','#7bffdf',2);dot(ctx,x,y,2.2,'#b6ffef')
      }
    }
    $('zoomText').textContent=Math.round(this.zoom*100)+'%'
  }
  hit(p,x,y,assets,showBones=true){
    if(showBones){
      let near=null,dist=13;
      for(let b of p.bones){
        const pt=this.screen.get(b.id), d=Math.hypot(pt.x-x,pt.y-y);
        if(d<dist){near=b.id;dist=d}
      }
      if(near)return near
    }
    const point=this.matrix.inverse().transformPoint({x,y});
    const test=document.createElement('canvas');test.width=test.height=1;
    const ctx=test.getContext('2d',{willReadFrequently:true});
    for(let o of [...p.parts].reverse()){
      const q=place(this.world,o).inverse().transformPoint(point), u=q.x/o.w+.5,v=.5-q.y/o.h;
      if(u<0||u>1||v<0||v>1)continue;
      let im=assets.get(o.id);
      ctx.clearRect(0,0,1,1);ctx.drawImage(im,Math.floor(u*im.width),Math.floor(v*im.height),1,1,0,0,1,1);
      if(ctx.getImageData(0,0,1,1).data[3]>18)return o.bone
    }
    return null
  }
}
export class Timeline{
  constructor(){this.expanded=false;this.rows=[];this.rowH=28}
  x(t){return this.left+t/this.duration*this.usable}
  time(x){return rounded(clamp((x-this.left)/this.usable*this.duration,0,this.duration),5)}
  head(t){$('needle').style.left=Math.round(this.x(t))+'px'}
  draw(p,c,selected,t){
    const canvas=$('trackCanvas'),ruler=$('ruler'),list=$('lanes');
    this.rows=p.bones.filter(b=>this.expanded||b.id===selected||c.tracks[b.id]);
    canvas.style.height=Math.max(list.clientHeight,this.rows.length*this.rowH)+'px';
    const [ctx]=fitCanvas(canvas),[rc]=fitCanvas(ruler);
    const w=canvas.clientWidth,h=canvas.clientHeight;
    this.left=$('outliner').clientWidth+10;this.usable=w-this.left-25;this.duration=c.duration;
    const step=[.025,.05,.1,.2,.25,.5,1,2,5,10,20].find(v=>this.usable*v/c.duration>55)||30;
    ctx.fillStyle='#161923';ctx.fillRect(0,0,w,h);
    ctx.fillStyle='#1c1f29';ctx.fillRect(0,0,this.left-10,h);
    rc.fillStyle='#1b1e28';rc.fillRect(0,0,ruler.clientWidth,27);
    rc.textAlign='left';rc.font='11px "Segoe UI", "Microsoft YaHei UI",sans-serif';rc.fillStyle='#929cb4';rc.fillText('关节轨道',17,18);
    rc.fillText(this.rows.length+' / '+p.bones.length,this.left-66,18);
    rc.font='11px Consolas, monospace';rc.textAlign='center';
    for(let n=0;n<=c.duration/step*5+.0001;n++){
      let x=Math.round(this.x(n*step/5))+.5;
      if(n%5===0){
        rc.fillStyle='#9ba4bb';rc.fillText(rounded(n*step/5,3)+'s',x,14);line(ctx,x,0,x,h,'#2c3040');
      }
      line(rc,x,n%5===0?18:22,x,27,'#45495c')
    }
    for(let i=0;i<this.rows.length;i++){
      const b=this.rows[i],y=(i+.5)*this.rowH,on=selected===b.id;
      if(on){ctx.fillStyle='#8e74f026';ctx.fillRect(0,y-this.rowH/2,w,this.rowH)}
      line(ctx,0,y+this.rowH*.5-.5,w,y+this.rowH*.5-.5,'#292d39');
      const keys=c.tracks[b.id]||[];
      ctx.fillStyle=on?'#e0d7ff':'#adb4c9';ctx.font='12px "Segoe UI","Microsoft YaHei UI",sans-serif';
      ctx.fillText(b.label,35,y+4,this.left-86);
      ctx.fillStyle='#858da5';ctx.font='11px Consolas';ctx.fillText(String(keys.length),this.left-43,y+4);
      dot(ctx,20,y,3,on?'#b6a6ff':'#71788c');
      if(keys.length>1)line(ctx,this.x(keys[0].t),y,this.x(keys.at(-1).t),y,on?'#9479fc81':'#5a617861',2);
      for(let k of keys){
        const x=this.x(k.t),size=on?7.2:5.5;
        ctx.save();ctx.translate(x,y);ctx.rotate(Math.PI*.25);
        ctx.fillStyle=on?(Math.abs(k.t-t)<.00001?'#73ffde':'#b49bff'):'#777da2';
        ctx.fillRect(-size/2,-size/2,size,size);ctx.restore()
      }
    }
    this.head(t)
  }
}
