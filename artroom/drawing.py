"""Limited ink artwork with bounded, editable line and Bezier paths. No markup from the model is accepted."""
from studio.motion import obj,enum,array,num
from studio.rig import ROLES,FIELDS
from studio.models import infer
from . import brief

INKS=("paper","ink","accent","spot")
def schema(actor=False):
    text={"type":"string"}
    mark=obj(fill=enum(*INKS,"none"),stroke=enum(*INKS,"none"),width=num(0,22),
             path={"type":"string"})
    layer=obj(id=text,label=text,parent=text,role=enum(*ROLES[1:]),x=num(0,512),y=num(0,512),marks=array(mark,1,23))
    fields=dict(id=text,layers=array(layer,2 if actor else 1,14))
    if actor:
        fields.update(seconds=num(.6,7),keys=array(obj(joint=text,channel=enum(*FIELDS),at=num(0,1),value=num(-160,160)),2,32))
    return obj(**fields)


DRAW="""You are personally responsible for the final, original illustration. You can draw precise freeform contours. Think like an experienced print illustrator.
Use an upright 512 square coordinate sheet, (0,0) top left, plus Y down. Keep the WHOLE subject in [22,490] on both axes.
A strong cropped-in silhouette should occupy at least 82% of the sheet along one dimension. Use purposeful tapering strokes, graceful negative space.
Only four spot inks allowed (paper, ink, accent and spot). Outside contours are transparent. No generic stock decoration or lettering.
Each mark uses one absolute SVG-like path: M x y, L x y, Q cx cy x y, C ax ay bx by x y, Z close. ONLY those 5 uppercase commands. No other commands or shorthand, no masks or SVG strings.
Use one subpath per mark. End fills with Z. stroke width in canvas units. Set width to zero for no stroke. No background panel.
Layer.id and id must start with an English letter, then alphanumerics only, all layer IDs unique. label is a short Chinese label.
Use 20-46 marks total, grouped in back-to-front layers. Prioritize meaningful silhouette, asymmetry, careful overlap, well-placed rich shapes.
Use a few varied carved interior marks where they describe the form. Do not make every contour wavy. Do not tile texture.
"""
ACTOR="""Make an articulated sprite, 5 to 9 independent layers, no ground or environmental effects. Each x,y is the ABSOLUTE pivot of its layer.
There is an implicit root at (256,480). Parent names MUST be actual other layer IDs or root. Body under root, head under body.
Each layer describes the actual visible part painted in absolute coordinates. Use generous overlapping tabs at wing and joint pivots.
Screen-left/right wing can use armL and armR; real tail=tail, tool=prop. Include an expressive looping action.
Keys belong to layer IDs or root. at is FRACTION of total length 0..1. x,y are offset pixels in parent space, Y up for motion. r=CCW degrees, sx/sy=multipliers, positive. No duplicate frame for a joint+channel+time. Natural rest at 0 and 1 is automatic, send only interior keys. Keep extrema controlled and hinges connected. Sequential anticipation, main action, follow-through."""
PICTURE="""Create a freestanding single illustrated object or narrative vignette with 1-6 labelled groups. Each has parent=root and role=other; x,y its visual center. Compose a believable object used in a very particular situation. Use the project ink, brush and primary action. No icon backing, geometric background, title, brand, fake copy, or UI mockup."""

def commission(direction,prompt,actor,provider='codex',model=None,revision=''):
    job=brief.workflow(direction,"character" if actor else "illustrator","actor" if actor else "visual",prompt,revision)
    rule=DRAW+(ACTOR if actor else PICTURE)+brief.context(job)
    result,meta=infer(provider,model,rule,job["instructions"]["direction"],schema(actor))
    return result,{**meta,"role":job["role"],"briefHash":job["briefHash"],"removed":job["removed"]}


import copy
import html
import math
import re
from functools import lru_cache

from PIL import Image, ImageDraw
from studio import rig
from studio.characters import project,part,bone
from studio.motion import easy,compile_clip

PATH_TOKEN=re.compile(r"[MLHVQCZ]|-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
COUNT={"M":2,"L":2,"H":1,"V":1,"Q":4,"C":6}


@lru_cache(maxsize=1536)
def contours(path):
    """Do not pass user markup to an SVG engine. Only validated coordinate commands can be emitted."""
    rig.require(isinstance(path,str) and 1<=len(path)<=3000,"轮廓路径为空或过长")
    tokens=PATH_TOKEN.findall(path)
    rig.require(not re.sub(r"[\s,]","",PATH_TOKEN.sub("",path)) and len(tokens)<=600,"只接受 M、L、H、V、Q、C、Z 轮廓")
    curves=[]
    pts=[]
    x=y=0.
    index=0;cmd=None
    while index<len(tokens):
        if tokens[index].isalpha():
            cmd=tokens[index];index+=1
        if cmd=="Z":
            rig.require(len(pts)>=2,"路径缺少起点")
            curves.append((tuple(pts),True));x,y=pts[0];pts=[];cmd=None
            continue
        rig.require(cmd in COUNT and (cmd=="M" or pts),"路径需要 M 起点")
        n=COUNT[cmd]
        rig.require(index+n<=len(tokens),"路径坐标不完整")
        args=[rig.number(float(t),-96,608) for t in tokens[index:index+n]]
        index+=n
        if cmd=="M":
            if len(pts)>1:curves.append((tuple(pts),False))
            x,y=args
            pts=[(x,y)]
            cmd="L"
        elif cmd in ("L","H","V"):
            if cmd=="L":x,y=args
            elif cmd=="H":x=args[0]
            else:y=args[0]
            pts.append((x,y))
        else:
            coords=[(x,y),*zip(args[::2],args[1::2])]
            length=sum(math.dist(p,q) for p,q in zip(coords,coords[1:]))
            steps=max(4,min(70,math.ceil(length/5)))
            for j in range(1,steps+1):
                t=j/steps
                v=coords
                while len(v)>1:
                    v=[(a[0]*(1-t)+b[0]*t,a[1]*(1-t)+b[1]*t) for a,b in zip(v,v[1:])]
                pts.append(v[0])
            x,y=coords[-1]
        rig.require(len(pts)<6000,"单条路径过于复杂")
    if len(pts)>1:curves.append((tuple(pts),False))
    rig.require(curves,"未获得轮廓")
    return tuple(curves)


def sanitize(spec,actor):
    rig.require(type(spec) is dict,"需要结构化画稿")
    data=dict(id=rig.identifier(spec['id']),layers=[])
    ids={"root"}
    marks=0
    for p in rig.items(spec['layers'],14,2 if actor else 1):
        key=rig.identifier(p['id'])
        rig.require(key.lower() not in ids and p['role'] in ROLES[1:],"部件命名或角色不正确")
        ids.add(key.lower())
        layer=dict(id=key,label=rig.word(p['label'],48),parent=rig.identifier(p['parent']),role=p['role'],
                   x=rig.number(p['x'],0,512),y=rig.number(p['y'],0,512),marks=[])
        for mark in rig.items(p['marks'],23):
            marks+=1
            rig.require(marks<=140,"图形超过 140 条")
            for field in ('fill','stroke'):
                rig.require(mark.get(field) in (*INKS,'none'),"请只使用项目色板")
            rig.require(mark['fill']!='none' or (mark['stroke']!='none' and mark["width"]>0),"不可见的笔画")
            contours(mark["path"])
            layer["marks"].append(dict(fill=mark['fill'],stroke=mark['stroke'],path=mark['path'],
                                       width=rig.number(mark["width"],0,22)))
        data['layers'].append(layer)
    if actor:
        data.update(seconds=rig.number(spec['seconds'],.6,7),keys=[])
        used=set()
        for k in rig.items(spec["keys"],32,2):
            key=(k["joint"],k["channel"],rig.number(k["at"],0,1))
            rig.require(key not in used and key[1] in FIELDS and key[0] in {"root",*[r['id'] for r in data['layers']]},"动作关节缺失或关键帧重复")
            used.add(key)
            data['keys'].append(dict(joint=key[0],channel=key[1],at=key[2],value=rig.number(k['value'],.1,3) if key[1] in ('sx','sy') else rig.number(k['value'],-160,160)))
    return data


def stroke_width(mark,medium):
    if mark["stroke"]=="none" or not mark["width"]:return 0
    raw=mark["width"]
    if medium=='cel':return 3.5 if raw<4.5 else 6.5
    if medium=='press':return max(1.6,raw*1.06)
    if medium=='pixel':return max(512/96,round(raw*96/512)*512/96)
    return max(.9,raw*.86)


def draw_piece(layer,d,size):
    medium=d["medium"]
    px=96 if medium=="pixel" else max(1024,min(2400,size*2))
    image=Image.new("RGBA",(px,px))
    pen=ImageDraw.Draw(image)
    scale=px/512
    colors=dict(zip(INKS,d["colors"]))
    colors["none"]=None
    vector=[f'<g id="{layer["id"]}"><title>{html.escape(layer["label"])}</title>']
    for m in layer["marks"]:
        fill,edge=colors[m["fill"]],colors[m["stroke"]]
        width=stroke_width(m,medium)
        for seq,closed in contours(m["path"]):
            pts=[(round(x*scale),round(y*scale)) for x,y in seq]
            if fill and len(pts)>=3:pen.polygon(pts,fill=fill)
            if edge and width:
                if closed:pts.append(pts[0])
                lw=max(1,round(width*scale))
                if medium=='pen' and len(pts)>2:
                    for j in range(len(pts)-1):
                        start,end=pts[j],pts[j+1]
                        theta=math.atan2(end[1]-start[1],end[0]-start[0])
                        nib=.8+math.sin(theta+.4)**2*.46
                        if not closed:nib*=.52+.55*math.sin(math.pi*(j+.5)/(len(pts)-1))**.65
                        w=max(1,round(lw*nib))
                        pen.line([start,end],fill=edge,width=w)
                        pen.ellipse((start[0]-w*.44,start[1]-w*.44,start[0]+w*.44,start[1]+w*.44),fill=edge)
                else:
                    pen.line(pts,fill=edge,width=lw,joint='curve' if medium=='cel' else None)
                    if medium=='cel' and not closed:
                        for x,y in (pts[0],pts[-1]):pen.ellipse((x-lw/2,y-lw/2,x+lw/2,y+lw/2),edge)
        vector.append(f'<path fill="{fill or "none"}" stroke="{edge or "none"}" stroke-width="{width:.2f}" stroke-linejoin="round" d="{html.escape(m["path"],quote=True)}"/>')
    vector.append('</g>')
    cropped=image.getbbox()
    rig.require(cropped,"有图层没有可见内容")
    return image.resize((size,size),Image.Resampling.NEAREST if medium=='pixel' else Image.Resampling.LANCZOS),''.join(vector)


def render(plan,d,size=1024):
    from studio.rig import b64
    d=brief.validate(d)
    data=sanitize(plan,"keys" in plan)
    size=max(96,min(2048,int(size)))
    px=96 if d["medium"]=="pixel" else size
    im=Image.new('RGBA',(px,px))
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">']
    for layer in data['layers']:
        image,g=draw_piece(layer,d,px)
        im.alpha_composite(image)
        svg.append(g)
    if d["medium"]=="pixel":
        svg=svg[:1]+['<image width="512" height="512" style="image-rendering:pixelated" href="data:image/png;base64,'+b64(im)+'"/>']
        im=im.resize((size,size),Image.Resampling.NEAREST)
    svg.append('</svg>')
    return im,''.join(svg)


def character(plan,d,model,prompt):
    data=sanitize(plan,True)
    d=brief.validate(d)
    actor=brief.cast(d)
    p=project(data['id'],actor['name'])
    pivots={"root":(256,480)}
    for layer in data['layers']:pivots[layer["id"]]=(layer["x"],layer["y"])
    bone(p,"root","")
    used={"root"}
    while len(used)<len(pivots):
        before=len(used)
        for layer in data["layers"]:
            key,parent=layer["id"],layer["parent"]
            if key in used or parent not in used:continue
            dx,dy=pivots[parent]
            x,y=pivots[key]
            bone(p,key,parent,x-dx,dy-y,role=layer["role"],label=layer['label'])
            used.add(key)
        rig.require(len(used)>before,"父骨缺失或存在循环")
    size=576 if d["medium"]=="pixel" else 1024
    factor=512/size
    for layer in data['layers']:
        im,_=draw_piece(layer,d,size)
        key=layer["id"];px,py=pivots[key]
        a,b,c,f=im.getbbox()
        part(p,key,key,im.crop((a,b,c,f)),(a+c)*factor/2-px,py-(b+f)*factor/2,
             w=(c-a)*factor,h=(f-b)*factor)
    motion=easy("custom",data["seconds"])
    motion["accents"]=data["keys"]
    clip,warnings=compile_clip(p,motion,"alive",model,prompt)
    p["clips"].append(clip)
    p["brief"]=d
    p["drawing"]=data
    p["artTag"]=brief.digest({"parts":p["parts"],"bones":p["bones"]})
    final=rig.validate(p)
    final.update(brief=d,drawing=data)
    final["artTag"]=brief.digest({"parts":final["parts"],"bones":final["bones"]})
    return final,warnings
