"""Independent sampler for a documented single-atlas Spine JSON subset.

Captures display geometry, not an editable copy of the original authoring project.
It never executes the input and never opens a path referenced in the document.
"""
import bisect
import io
import json
import math
import zipfile

import numpy as np
from PIL import Image

from studio.rig import require, number, items, word, encode_png
from . import mesh


def atlas_layout(text):
    require(isinstance(text,str) and len(text)<1000000,"图集文本过大")
    pages={};regions={}
    group=None
    for line in text.strip().splitlines():
        line=line.strip()
        if not line:
            group=None
            continue
        if ":" not in line:
            if group is None:
                require(not pages,"目前只支持单页图集")
                group={}
                pages[line]=group
            else:
                require(line not in regions,"图集有同名区域")
                group={}
                regions[line]=group
            continue
        k,values=line.split(":",1)
        require(group is not None,"图集文件格式错误")
        group[k.strip()]=[v.strip() for v in values.split(",")]
    require(len(pages)==1 and 0<len(regions)<=1200,"缺少图集页面或区域过多")
    page=next(iter(pages.values()))
    boxes={}
    for key,entry in regions.items():
        if "bounds" in entry:
            x,y,w,h=map(int,entry["bounds"])
        else:
            x,y=map(int,entry["xy"]);w,h=map(int,entry["size"])
        if "offsets" in entry:
            ox,oy,ow,oh=map(int,entry["offsets"])
        else:
            ox,oy=map(int,entry.get("offset",[0,0]));ow,oh=map(int,entry.get("orig",[w,h]))
        rotate=entry.get("rotate",["false"])[0].lower()
        require(rotate in ("false","true","0","90"),"仅支持未旋转及 90 度图块")
        require(w>0 and h>0 and ow>0 and oh>0 and min(x,y,ox,oy)>=0 and max(w,h,ow,oh)<=8192,"图集区域无效")
        boxes[key]=(x,y,w,h,ox,oy,ow,oh,rotate in ("true","90"))
    return page,boxes


def extract(blob):
    require(isinstance(blob,bytes) and len(blob)<=64_000_000,"压缩包过大")
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        entries=[n for n in z.infolist() if not n.is_dir()]
        require(0<len(entries)<1500 and sum(n.file_size for n in entries)<=125_000_000,"资源总大小或数量超限")
        require(len({n.filename.casefold() for n in entries})==len(entries),"压缩包内有同名文件")
        candidates=[]
        for f in entries:
            key=f.filename
            if not key.lower().endswith('.json') or f.file_size>24_000_000:continue
            prefix=key[:-5]
            files=set(z.namelist())
            atlas=next((prefix+ext for ext in (".atlas",".atlas.txt") if prefix+ext in files),None)
            if atlas:
                candidates.append((key,atlas,prefix+".png"))
        require(len(candidates)==1,"ZIP 中请放一套同名 JSON、atlas 或 atlas.txt 和 PNG")
        path,info,image=candidates[0]
        require(image in z.namelist(),"找不到与 JSON 同名的 PNG")
        return (json.loads(z.read(path).decode('utf-8-sig')),z.read(info).decode('utf-8-sig'),z.read(image))


def rgba(raw):
    require(isinstance(raw,str) and len(raw)==8,"颜色须为 RRGGBBAA")
    return [int(raw[i:i+2],16)/255 for i in range(0,8,2)]


def affine(x,y,r,sx,sy,shx=0,shy=0):
    a,b=math.radians(r+shx),math.radians(r+90+shy)
    return np.array([[math.cos(a)*sx,math.cos(b)*sy,x],
                     [math.sin(a)*sx,math.sin(b)*sy,y],[0,0,1]],np.float64)


def curve_weight(first,last,time,index,start,end,modern):
    span=end-start
    t=(time-start)/span
    bez=first[0]
    a,b=first[1][index],last[1][index]
    if bez is None or bez=="linear":return a+(b-a)*t
    if bez=="stepped":return a
    if modern:
        off=index*4
        require(isinstance(bez,list) and len(bez)>=off+4,"曲线参数不完整")
        x1,y1,x2,y2=bez[off:off+4]
        x1=(x1-start)/span;x2=(x2-start)/span
    else:
        x1,y1,x2,y2=bez
        y1=a+(b-a)*y1;y2=a+(b-a)*y2
    # Approximate the cubic by ten chords, then interpolate on the time axis.
    lx,ly=0.,a
    for n in range(1,11):
        v=n/10;w=1-v
        x=3*w*w*v*x1+3*w*v*v*x2+v**3
        y=w**3*a+3*w*w*v*y1+3*w*v*v*y2+v**3*b
        if x>=t or n==10:
            return ly+(y-ly)*(t-lx)/max(1e-9,x-lx)
        lx,ly=x,y
    return b


class Track:
    def __init__(self,kind,rows,modern):
        self.kind=kind
        self.times=[]
        self.vals=[]
        self.modern=modern
        for k in items(rows,5000):
            at=number(k.get('time',0),0,180)
            require(not self.times or at>=self.times[-1],"原始关键帧时间乱序")
            self.times.append(at)
            if kind=="rotate":v=[k.get("value",k.get("angle",0))]
            elif kind=="attachment":v=[k.get("name")]
            elif kind in ("color","rgba"):v=rgba(k["color"])
            elif kind=="alpha":v=[k.get("value",k.get("alpha",1))]
            else:v=[k.get(field,1 if kind=="scale" else 0) for field in ("x","y")]
            bez=k.get("curve")
            if not modern and type(bez) in (int,float):
                bez=[bez,k.get("c2",0),k.get("c3",1),k.get("c4",1)]
            if kind!="attachment":
                for value in v:number(value,-100000,100000)
            self.vals.append((bez,v))

    def at(self,time):
        n=bisect.bisect_right(self.times,time+1.e-8)-1
        if n<0:return None
        if n+1==len(self.times) or self.kind=="attachment":
            return self.vals[n][1]
        return [curve_weight(self.vals[n],self.vals[n+1],time,i,self.times[n],self.times[n+1],self.modern)
                for i in range(len(self.vals[n][1]))]


class Reader:
    def __init__(self,doc,atlas,texture,pma=None):
        self.doc=doc
        self.atlas=atlas
        self.version=str(doc['skeleton'].get("spine",""))
        require(self.version.startswith(("3.8.","4.2.","4.3.")),"仅支持 3.8 / 4.2 / 4.3 JSON 子集")
        self.modern=not self.version.startswith("3.")
        page,self.regions=atlas_layout(atlas)
        with Image.open(io.BytesIO(texture),formats=["PNG"]) as im:
            require(max(im.size)<=4096 and min(im.size)>1 and im.width*im.height<=14000000,"单页纹理过大或太小")
            self.size=im.size
            self.texture=encode_png(im.convert("RGBA"))
        if 'size' in page:
            require(tuple(map(int,page['size']))==self.size,"图集尺寸与纹理不符")
        self.pma=(page.get("pma",['false' if self.modern else 'true'])[0].lower()=='true') if pma is None else bool(pma)
        require(not any(doc.get(k) for k in ["ik","transform","path","physics","constraints"]),"含约束，需在原工具中烘焙后再导入")
        self.bones=items(doc["bones"],192)
        self.slots=items(doc["slots"],200)
        self.ids=[word(b["name"],128) for b in self.bones]
        self.parents=[]
        require(len(set(self.ids))==len(self.ids),"骨骼重名")
        for i,b in enumerate(self.bones):
            require(b.get("inherit","normal")=="normal" and b.get("transform","normal")=="normal","暂不支持特殊继承")
            parent=self.ids.index(b["parent"]) if "parent" in b else -1
            require(parent<i,"骨架不是父骨优先顺序")
            self.parents.append(parent)
        skins=doc["skins"]
        if isinstance(skins,list):
            self.skin=next((x['attachments'] for x in skins if x.get('name')=='default'),None)
        else:self.skin=skins.get('default')
        require(self.skin is not None,"缺少默认皮肤")
        self.clips=doc['animations']
        require(0<len(self.clips)<=150,"没有动画或动画过多")
        self.cache={}

    def attachment(self,s,name):
        ident=s['name']+'/'+name
        if ident in self.cache:return self.cache[ident]
        obj=self.skin[s["name"]][name]
        kind=obj.get("type","region")
        require(kind in ("mesh","region") and not obj.get("sequence"),"暂不支持裁剪、序列、关联网格等附件")
        image=obj.get("path",obj.get("name",name))
        require(image in self.regions,"图集缺少附件")
        x,y,w,h,ox,oy,ow,oh,rot=self.regions[image]
        W,H=self.size
        require(x+(h if rot else w)<=W and y+(w if rot else h)<=H,"图块超出纹理")
        joint=self.ids.index(s["bone"])
        if kind=="mesh":
            uv=np.asarray(obj["uvs"],float).reshape(-1,2)
            require(3<=len(uv)<=5000,"网格顶点数超限")
            packed=uv*[ow,oh]-[ox,oh-h-oy]
            tris=obj['triangles']
            require(len(tris)%3==0 and len(tris)<=30000 and min(tris)>=0 and max(tris)<len(uv),"三角形索引无效")
            src=obj["vertices"]
            if len(src)==2*len(uv):
                mat=np.column_stack([np.array(src).reshape(-1,2),np.ones(len(uv))])
                bones=np.full(len(uv),joint)
                spans=None
            else:
                bones=[];loc=[];spans=[];n=0
                for _ in uv:
                    count=src[n];n+=1
                    require(type(count) is int and 1<=count<=32,"网格权重数量无效")
                    spans.append(len(bones))
                    for _ in range(count):
                        b,px,py,weight=src[n:n+4];n+=4
                        require(type(b) is int and 0<=b<len(self.ids),"网格骨骼索引无效")
                        bones.append(b);loc.append([px*weight,py*weight,weight])
                require(n==len(src),"权重数据未完整使用")
                mat=np.asarray(loc,float)
        else:
            left,bottom=ox-ow/2,oy-oh/2
            right,top=left+w,bottom+h
            local=affine(obj.get("x",0),obj.get("y",0),obj.get("rotation",0),
                         obj.get("width",ow)/ow*obj.get("scaleX",1),obj.get("height",oh)/oh*obj.get("scaleY",1))
            mat=np.array([[right,bottom,1],[left,bottom,1],[left,top,1],[right,top,1]],float)@local.T
            packed=np.array([[w,h],[0,h],[0,0],[w,0]],float)
            bones=np.full(4,joint);spans=None;tris=[0,1,2,0,2,3]
        if rot:packed=np.column_stack([packed[:,1],w-packed[:,0]])
        uv=((packed+[x,y])/[W,H]).reshape(-1)
        require(np.isfinite(uv).all() and np.max(abs(uv))<=8,"纹理坐标无效")
        info=dict(uv=uv.tolist(),tris=tris,blend=s.get("blend","normal"))
        require(info["blend"] in ("normal","additive"),"仅支持普通和叠加发光混合")
        result=(ident,info,np.asarray(bones),mat,spans,rgba(obj.get("color","ffffffff")))
        self.cache[ident]=result
        return result

    def select(self,clip):
        require(clip in self.clips,"未找到指定的动画片段")
        group=self.clips[clip]
        require(not (set(group)-{'bones','slots','events'}),"含变形、换序或约束轨道，需预烘焙")
        def decode(name,supported,available):
            result={}
            for joint,channels in group.get(name,{}).items():
                require(joint in available and not (set(channels)-set(supported)), "不支持的动画目标或轨道")
                result[joint]=[Track(k,v,self.modern) for k,v in channels.items()]
            return result
        self.btracks=decode("bones",["rotate","translate","scale","shear"],self.ids)
        self.stracks=decode("slots",["rgba","color","alpha","attachment"],[s["name"] for s in self.slots])
        times=[t.times[-1] for maps in (self.btracks,self.stracks) for row in maps.values() for t in row]
        self.events=[dict(time=number(q.get("time",0),0,180),name=word(q["name"],96)) for q in group.get("events",[])]
        self.duration=max(times+[e["time"] for e in self.events]+[0])
        require(self.duration>0 and self.duration<=180,"动画时长无效")
        self.keys={}
        return self

    def frame(self,t,custom=None):
        world=np.empty((len(self.bones),3,3))
        points=[]
        for i,b in enumerate(self.bones):
            x,y=b.get('x',0),b.get('y',0)
            r,sx,sy=b.get('rotation',0),b.get('scaleX',1),b.get('scaleY',1)
            hx,hy=b.get('shearX',0),b.get('shearY',0)
            for track in self.btracks.get(b['name'],[]) if custom is None else []:
                value=track.at(t)
                if value is None:continue
                if track.kind=='rotate':r+=value[0]
                if track.kind=='translate':x+=value[0];y+=value[1]
                if track.kind=='scale':sx*=value[0];sy*=value[1]
                if track.kind=='shear':hx+=value[0];hy+=value[1]
            if custom is not None:
                change=custom.get(b['name'],{})
                x+=change.get('x',0);y+=change.get('y',0);r+=change.get('turn',0)
                sx*=1+change.get('width',0);sy*=1+change.get('height',0)
            local=affine(x,y,r,sx,sy,hx,hy)
            parent=self.parents[i]
            world[i]=world[parent]@local if parent>=0 else local
            points.append([float(world[i,0,2]),float(world[i,1,2]),x,y,r,sx,sy,hx,hy])
        visible=[]
        for s in self.slots:
            name=s.get("attachment")
            color=rgba(s.get('color','ffffffff'))
            for track in self.stracks.get(s['name'],[]) if custom is None else []:
                val=track.at(t)
                if val is None:continue
                if track.kind=="attachment":name=val[0]
                elif track.kind=="alpha":color[3]=val[0]
                else:color=val
            if name is None:continue
            key,info,bones,coords,spans,tint=self.attachment(s,name)
            xy=np.einsum("nij,nj->ni",world[bones,:2],coords)
            if spans is not None:xy=np.add.reduceat(xy,spans,axis=0)
            self.keys[key]=info
            visible.append(dict(key=key,vertices=xy.reshape(-1).tolist(),rgba=[a*b for a,b in zip(color,tint)]))
        return dict(points=points,visible=visible)

    def capture(self,count=128,program=None):
        frames=[]
        duration=program["seconds"] if program else self.duration
        for i in range(count):
            custom=None
            if program:
                custom={joint:{k:sequence[i] for k,sequence in values.items()} for joint,values in program["tracks"].items()}
            f=self.frame(i*duration/(count-1),custom)
            if i==0:
                require(sum(len(v["vertices"]) for v in f["visible"])*count<=3200000,"网格过大，请减少采样数")
            frames.append(f)
        return dict(duration=duration,version=self.version,ids=self.ids,keys=self.keys,frames=frames,events=self.events if not program else [])

    def bake(self,clip,loop=True,quality=128,name='Surface',program=None):
        self.select(clip)
        n=program["count"] if program else quality
        require(type(n) is int and 3<=n<=300,"采样数量超出限制")
        raw=self.capture(n,program)
        view=mesh.viewport([raw],512,512)
        fitted=mesh.fit(raw,1,.12/view[-1])
        result=mesh.project(fitted,self.texture,name,loop,clip,view)
        result["pma"]=self.pma
        result["setup"]=dict(version=self.version,bones=self.bones,slots=self.slots,
                             attachments=self.skin,atlas=self.atlas)
        from .choreography import suggest
        result["binding"]=suggest(self.ids)
        return result


def from_setup(p):
    import base64
    s=p["setup"]
    graph={"skeleton":{"spine":s["version"]},"bones":s["bones"],"slots":s["slots"],
           "skins":[{"name":"default","attachments":s["attachments"]}],
           "animations":{"setup":{"bones":{s['bones'][0]['name']:{"rotate":[{"time":0},{"time":1}]}}}}}
    return Reader(graph,s["atlas"],base64.b64decode(p["texture"],validate=True),p["pma"])


def import_zip(blob,clip='',quality=128,loop=True,pma=None,name='Surface'):
    reader=Reader(*extract(blob),pma=pma)
    return reader.bake(clip or next(iter(reader.clips)),loop,quality,name)
