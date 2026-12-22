"""Portable evaluated mesh clips, sparse key fitting and independent premultiplied rendering."""
import base64
import copy
import math
import numpy as np
from PIL import Image
from studio.rig import require, number, identifier, decode_image, word

FORMAT="mw-surface-1"


def shape(sample):
    return [(s["key"],len(s["vertices"])) for s in sample["visible"]]


def mix(a,b,u):
    if u<=1e-9:return a
    if u>=1-1e-9:return b
    right={v["key"]:v for v in b["visible"]}
    def blended(values1,values2):
        return [x+(y-x)*u for x,y in zip(values1,values2)]
    pieces=[]
    for v in a["visible"]:
        other=right.get(v["key"],v)
        pieces.append(dict(key=v["key"],vertices=blended(v["vertices"],other["vertices"]),rgba=blended(v["rgba"],other["rgba"])))
    return dict(visible=pieces,points=[blended(x,y) for x,y in zip(a["points"],b["points"])])


def sample(clip,position):
    from bisect import bisect_right
    times=clip["times"]
    h=bisect_right(times,position)
    if h==0:return clip["frames"][0]
    if h==len(times):return clip["frames"][-1]
    return mix(clip["frames"][h-1],clip["frames"][h],(position-times[h-1])/(times[h]-times[h-1]))


def simplify(frames,times,epsilon=.35,tint=.02):
    """Keep temporal discontinuities. Fit only supplied training samples."""
    always={0,len(frames)-1}
    for n,(a,b) in enumerate(zip(frames,frames[1:])):
        if shape(a)!=shape(b):
            always.update((n,n+1))
    vectors=[]
    for f in frames:
        points=[n for p in f["points"] for n in p[:2]]
        for item in f["visible"]:
            points.extend(item["vertices"])
            points.extend(v*epsilon/tint for v in item["rgba"])
        vectors.append(np.asarray(points,dtype=np.float64))
    queue=list(zip(sorted(always),sorted(always)[1:]))
    while queue:
        lo,hi=queue.pop()
        if hi-lo<=1:continue
        start,end=vectors[lo],vectors[hi]
        worst,idx=0,lo
        for k in range(lo+1,hi):
            delta=(times[k]-times[lo])/(times[hi]-times[lo])
            diff=np.max(np.abs(vectors[k]-(start+(end-start)*delta)))
            if diff>worst:
                worst,idx=diff,k
        if worst>epsilon:
            always.add(idx)
            queue.extend(((lo,idx),(idx,hi)))
    return sorted(always)


def fit(raw,step=1,tolerance=.4):
    indices=list(range(0,len(raw["frames"]),step))
    if indices[-1]!=len(raw["frames"])-1:
        indices.append(len(raw["frames"])-1)
    frames=[raw["frames"][i] for i in indices]
    times=[i/(len(raw["frames"])-1) for i in indices]
    sub=simplify(frames,times,tolerance)
    return {**raw,"times":[times[k] for k in sub],"frames":[frames[k] for k in sub]}


def viewport(clips,width=384,height=384):
    lo=np.array([np.inf,np.inf])
    hi=-lo
    for clip in clips:
        for frame in clip["frames"]:
            for part in frame["visible"]:
                if part["rgba"][-1]<.01:continue
                pts=np.asarray(part["vertices"]).reshape(-1,2)
                lo=np.minimum(lo,pts.min(axis=0))
                hi=np.maximum(hi,pts.max(axis=0))
    require(np.isfinite(lo).all() and (hi>lo).all(),"网格动画没有可见范围")
    mid=(lo+hi)*.5
    scale=float((np.array([width,height])/(hi-lo)).min()*.93)
    return [width,height,float(mid[0]),float(mid[1]),scale]


def rig_texture(im,premultiplied=True):
    tex=np.asarray(im.convert("RGBA"),dtype=np.float32)*(1/255.)
    if not premultiplied:
        tex[:,:,:3]*=tex[:,:,3:4]
    return tex


def render(data,frame,tex,view):
    """One texture lookup per destination pixel per slot. No antialias seams on shared triangles."""
    w,h,ox,oy,scale=view
    img=np.zeros((h,w,4),np.float32)
    th,tw=tex.shape[:2]
    for layer in frame["visible"]:
        tint=layer["rgba"]
        if tint[3]<.0001:continue
        geometry=data["keys"][layer["key"]]
        uv=np.array(geometry["uv"],np.float32).reshape(-1,2)*np.array([tw,th],np.float32)-.5
        v=np.asarray(layer["vertices"],np.float32).reshape(-1,2).copy()
        v[:,0]=(v[:,0]-ox)*scale+(w-1)/2
        v[:,1]=(oy-v[:,1])*scale+(h-1)/2
        left,top=np.maximum(0,np.floor(v.min(axis=0)).astype(int))
        right,bottom=np.minimum([w,h],np.ceil(v.max(axis=0)).astype(int)+1)
        if right<=left or bottom<=top:continue
        v[:,0]-=left
        v[:,1]-=top
        xgrid=np.arange(right-left,dtype=np.float32)
        ygrid=np.arange(bottom-top,dtype=np.float32)
        uu=np.full((len(ygrid),len(xgrid)),-5,dtype=np.float32)
        vv=np.empty_like(uu)
        for i,j,k in np.asarray(geometry["tris"],int).reshape(-1,3):
            a,b,c=v[i],v[j],v[k]
            d,e=b-a,c-a
            den=d[0]*e[1]-d[1]*e[0]
            if abs(den)<.0001:continue
            x1=max(0,math.ceil(min(a[0],b[0],c[0])))
            x2=min(len(xgrid),math.floor(max(a[0],b[0],c[0]))+1)
            y1=max(0,math.ceil(min(a[1],b[1],c[1])))
            y2=min(len(ygrid),math.floor(max(a[1],b[1],c[1]))+1)
            if y2<=y1 or x2<=x1:continue
            dx=xgrid[None,x1:x2]-a[0]
            dy=ygrid[y1:y2,None]-a[1]
            u=(dx*e[1]-dy*e[0])/den
            t=(dy*d[0]-dx*d[1])/den
            mask=(t>=-.0001)&(u>=-.0001)&(t+u<=1.0001)
            if not mask.any():continue
            for z,target in enumerate((uu,vv)):
                sub=target[y1:y2,x1:x2]
                values=uv[i,z]+(uv[j,z]-uv[i,z])*u+(uv[k,z]-uv[i,z])*t
                np.copyto(sub,values,where=mask)
        ys,xs=np.nonzero(uu>=-1)
        xx=uu[ys,xs].clip(0,tw-1.001)
        yy=vv[ys,xs].clip(0,th-1.001)
        x0,y0=xx.astype('i'),yy.astype('i')
        du=(xx-x0).astype('f')[:,None]
        dv=(yy-y0).astype('f')[:,None]
        src=((1-du)*tex[y0,x0]+du*tex[y0,x0+1])*(1-dv)+((1-du)*tex[y0+1,x0]+du*tex[y0+1,x0+1])*dv
        src[:,:3]*=np.array(tint[:3],np.float32)
        src*=tint[3]
        dst=img[top+ys,left+xs]
        if geometry.get("blend","Normal").lower()=="additive":
            dst[:,:3]+=src[:,:3]
            dst[:,3]=np.maximum(dst[:,3],src[:,3])
        else:
            dst=src+dst*(1-src[:,3:4])
        img[top+ys,left+xs]=dst
    return np.clip(img,0,1)


def as_image(pma,bg=None):
    pixels=pma.copy()
    if bg is not None:
        pixels[:,:,:3]+=np.asarray(bg,dtype='f')/255*(1-pixels[:,:,3:4])
        pixels[:,:,3]=1
    else:
        pixels[:,:,:3]/=np.maximum(pixels[:,:,3:4],1/255)
    return Image.fromarray(np.rint(np.clip(pixels,0,1)*255).astype('uint8'))


def project(raw,texture,name,loop,kind,view=None):
    return dict(format=FORMAT,name=identifier(name),title=word(kind),loop=loop,
                texture=base64.b64encode(texture).decode("ascii"),pma=True,
                view=view or viewport([raw],512,512),clip=raw)


def validate(p,check_texture=True):
    require(isinstance(p,dict) and p.get("format")==FORMAT,"请选择织动网格工程")
    name=identifier(p["name"])
    word(p["title"],128)
    require(type(p["loop"]) is bool and type(p["pma"]) is bool,"混合和循环参数非法")
    if check_texture:
        tex=decode_image(p["texture"])
        require(min(tex.size)>=2,"纹理过小")
    view=p["view"]
    require(len(view)==5 and all(type(k) is int and 16<=k<=2048 for k in view[:2]),"取景尺寸无效")
    number(view[2],-100000,100000);number(view[3],-100000,100000);number(view[4],.0001,10000)
    clip=p["clip"]
    number(clip["duration"],.01,180)
    require(1<=len(clip["ids"])<=192,"骨骼数无效")
    for k in clip["ids"]:word(k,128)
    require(1<=len(clip["keys"])<=500,"部件数量无效")
    for k,v in clip["keys"].items():
        word(k,256)
        require(6<=len(v['uv'])<=10000 and len(v["uv"])%2==0,"UV 数量无效")
        require(len(v["tris"])%3==0 and 3<=len(v["tris"])<=30000 and
                all(type(n) is int and 0<=n<len(v["uv"])//2 for n in v["tris"]),"三角形索引越界")
        require(v['blend'].lower() in ("normal","additive"),"不支持此混合模式")
        for a in v["uv"]:number(a,-8,8)
    ticks=clip["times"]
    require(2<=len(ticks)<=300 and len(ticks)==len(clip["frames"]) and ticks[0]==0 and ticks[-1]==1 and
            all(number(a,0,1)<number(b,0,1) for a,b in zip(ticks,ticks[1:])),"时间必须按 0 到 1 升序")
    total=0
    for f in clip["frames"]:
        require(len(f["points"])==len(clip["ids"]) and len(f["visible"])<=200,"帧内数据维度错误")
        for pos in f["points"]:
            require(len(pos)==9,"关节通道长度错误")
            for v in pos:number(v,-1000000,1000000)
        for part in f["visible"]:
            key=part["key"]
            require(key in clip["keys"] and len(part["rgba"])==4 and len(part["vertices"])==len(clip["keys"][key]["uv"]),"网格帧不完整")
            total+=len(part["vertices"])
            require(total<=3600000,"工程过大，请降低采样密度")
            for v in part["vertices"]:number(v,-1000000,1000000)
            for v in part["rgba"]:number(v,-.01,2)
    for e in clip.get("events",[]):
        word(e["name"],96);number(e['time'],0,180)
    if "brief" in p:
        from artroom import brief
        p=dict(p,brief=brief.validate(p['brief']))
    return p


def adjust(p,seconds=None,intensity=1.,mirror=False,loop=None,muted=()):
    result=copy.deepcopy(validate(p))
    c=result["clip"]
    if seconds is not None:
        factor=number(seconds,.1,180)/c["duration"]
        for e in c.get("events",[]):e["time"]*=factor
        c["duration"]=seconds
    if loop is not None:
        require(type(loop) is bool,"loop 须为布尔值")
        result["loop"]=loop
    number(intensity,0,2.5)
    require(isinstance(muted,(list,tuple)) and all(n in c["keys"] for n in muted),"隐藏的附件不存在")
    base=c["frames"][0]
    initial={v["key"]:v["vertices"] for v in base["visible"]}
    def deform(x,y,k):
        px=y+(x-y)*intensity
        return 2*result["view"][2]-px if mirror and k%2==0 else px
    neutral=copy.deepcopy(base["points"])
    for f in c["frames"]:
        for j,pt in enumerate(f["points"]):
            pt[:2]=[deform(pt[k],neutral[j][k],k) for k in (0,1)]
        for item in f["visible"]:
            if item["key"] in muted:item["rgba"]=[0]*4
            if item["key"] in initial:
                item["vertices"]=[deform(x,b,k) for k,(x,b) in enumerate(zip(item["vertices"],initial[item["key"]]))]
    result["view"]=viewport([c],*p["view"][:2])
    return validate(result,False)


def compare(a,b,samples=12):
    """Aligned phase comparison, using common camera for matching rigs, fitted view for others."""
    validate(a)
    validate(b)
    require(type(samples) is int and 4<=samples<=48,"对照数为 4 到 48")
    left,right=a["clip"],b["clip"]
    comparable=left['ids']==right['ids']
    view1=viewport([left,right] if comparable else [left],384,384)
    view2=view1 if comparable else viewport([right],384,384)
    tx1=rig_texture(decode_image(a['texture']),a['pma'])
    tx2=rig_texture(decode_image(b['texture']),b['pma'])
    scores=[]
    for i in range(samples):
        t=(i+.5)/samples
        q1,q2=sample(left,t),sample(right,t)
        pred=render(left,q1,tx1,view1)
        goal=render(right,q2,tx2,view2)
        m1=pred[:,:,3]>.1
        m2=goal[:,:,3]>.1
        union=m1|m2
        count=int(union.sum())
        if not count:continue
        row=dict(phase=round(t,6),iou=round(float((m1&m2).sum()/count),6),
                 rgb_mae=round(float(np.abs(pred[union,:3]-goal[union,:3]).mean()*255),3))
        if comparable:
            v=np.array(q1['points'])[:,:2]-np.array(q2['points'])[:,:2]
            row['joint_px']=round(float(np.linalg.norm(v,axis=1).mean()*view1[-1]),4)
        scores.append(row)
    require(scores,"没有可见前景，不能计算得分")
    result=dict(samples=len(scores),duration=[left['duration'],right['duration']],matched_ids=comparable,
               mean_iou=round(float(np.mean([row["iou"] for row in scores])),6),
               worst=round(min(row['iou'] for row in scores),6),
               mean_rgb_mae=round(float(np.mean([row["rgb_mae"] for row in scores])),4),
               views=[view1,view2],rows=scores)
    if comparable:result["joint_px"]=round(float(np.mean([row["joint_px"] for row in scores])),5)
    return result
