// A WebGL player for rigid and weighted pieces. Keys remain in source coordinates.
const VERTEX='attribute vec2 aXY; attribute vec2 aUV; uniform vec4 camera; varying vec2 uv; void main(){gl_Position=vec4((aXY-camera.xy)*camera.zw,0.,1.);uv=aUV;}';
const FRAGMENT='precision highp float; varying vec2 uv; uniform sampler2D sheet; uniform vec4 tint; uniform float glow; uniform float premul; void main(){vec4 c=texture2D(sheet,uv);gl_FragColor=vec4(c.rgb*mix(c.a,1.,premul)*tint.rgb*tint.a,c.a*tint.a*(1.-glow));}';
export class Player{
  constructor(canvas,transparent=false){
    this.canvas=canvas;
    const gl=this.gl=canvas.getContext('webgl',{antialias:true,alpha:transparent,preserveDrawingBuffer:true});
    if(!gl)throw Error('此设备未开启 WebGL，仍可通过导出 PNG 或引擎预览。');
    const program=this.program=gl.createProgram();
    for(const [text,kind] of [[VERTEX,gl.VERTEX_SHADER],[FRAGMENT,gl.FRAGMENT_SHADER]]){
      const s=gl.createShader(kind);gl.shaderSource(s,text);gl.compileShader(s);
      if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error('网格着色器编译失败');
      gl.attachShader(program,s);gl.deleteShader(s)
    }
    gl.linkProgram(program);
    if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error('无法创建网格播放器');
    gl.useProgram(program);
    this.attr=Object.fromEntries(['aXY','aUV'].map(k=>[k,gl.getAttribLocation(program,k)]));
    this.u=Object.fromEntries(['camera','sheet','tint','glow','premul'].map(k=>[k,gl.getUniformLocation(program,k)]));
    this.sheet=gl.createTexture();
    this.xy=gl.createBuffer();this.uv=gl.createBuffer();this.tris=gl.createBuffer();
    gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA);
    if(transparent)gl.clearColor(0,0,0,0);else gl.clearColor(.095,.112,.156,1)
  }
  async load(p,source){
    const gl=this.gl;
    const raw=atob(p.texture||source),bytes=new Uint8Array(raw.length);
    for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i);
    const image=await createImageBitmap(new Blob([bytes],{type:'image/png'}),{premultiplyAlpha:'none',colorSpaceConversion:'none'});
    gl.bindTexture(gl.TEXTURE_2D,this.sheet);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,image);image.close();
    this.data=p;this.cache=new Map();
    for(const [key,v] of Object.entries(p.clip.keys)){
      this.cache.set(key,{uv:new Float32Array(v.uv),tris:new Uint16Array(v.tris),add:v.blend.toLowerCase()==='additive'?1:0,
        positions:new Float32Array(v.uv.length),color:new Float32Array(4)})
    }
  }
  draw(t){
    if(!this.data)return;
    const gl=this.gl,p=this.data,clip=p.clip,ts=clip.times;
    const w=this.canvas.width,h=this.canvas.height;
    gl.viewport(0,0,w,h);gl.clear(gl.COLOR_BUFFER_BIT);
    const [vw,vh,cx,cy,scale]=p.view;
    gl.uniform4f(this.u.camera,cx,cy,2*scale/vw,2*scale/vh);
    gl.uniform1i(this.u.sheet,0);gl.uniform1f(this.u.premul,p.pma?1:0);
    let idx=0;while(idx+1<ts.length-1&&ts[idx+1]<=t)idx++;
    const a=clip.frames[idx],b=clip.frames[idx+1],u=Math.max(0,Math.min(1,(t-ts[idx])/(ts[idx+1]-ts[idx])));
    const right=new Map(b.visible.map(v=>[v.key,v]));
    for(const part of (t>=1?b:a).visible){
      const other=right.get(part.key)||part;
      const info=this.cache.get(part.key);
      for(let i=0;i<info.positions.length;i++)info.positions[i]=part.vertices[i]+(other.vertices[i]-part.vertices[i])*u;
      for(let i=0;i<4;i++)info.color[i]=part.rgba[i]+(other.rgba[i]-part.rgba[i])*u;
      if(info.color[3]<.001)continue;
      for(const [loc,buffer,data] of [[this.attr.aXY,this.xy,info.positions],[this.attr.aUV,this.uv,info.uv]]){
        gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.bufferData(gl.ARRAY_BUFFER,data,gl.STREAM_DRAW);
        gl.enableVertexAttribArray(loc);gl.vertexAttribPointer(loc,2,gl.FLOAT,false,0,0)
      }
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,this.tris);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,info.tris,gl.STREAM_DRAW);
      gl.uniform4fv(this.u.tint,info.color);gl.uniform1f(this.u.glow,info.add);
      gl.drawElements(gl.TRIANGLES,info.tris.length,gl.UNSIGNED_SHORT,0)
    }
  }
}
