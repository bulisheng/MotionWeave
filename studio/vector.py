"""Render a bounded drawing vocabulary supplied by a language model. No SVG, scripts or external paths."""
import re
from PIL import Image, ImageDraw

from .characters import bone,part,project
from .motion import array,enum,obj,num,compile_clip,easy
from .rig import identifier,word,items,number,require,validate,ROLES,FIELDS

FIGURES = ("ellipse", "box", "poly", "line")


def schema():
    text={"type":"string"}
    shape=obj(form=enum(*FIGURES),fill=text,edge=text,width=num(0,20),points=array(num(0,512),4,60))
    layer=obj(id=text,role=enum(*ROLES[1:]),parent=text,label=text,px=num(0,512),py=num(0,512),
              art=array(shape,1,24))
    accent=obj(joint=text,channel=enum(*FIELDS),at=num(0,1),value=num(-180,180))
    return obj(name=text,title=text,layers=array(layer,2,18),seconds=num(.5,8),keys=array(accent,1,32))


PROMPT="""You are a character illustrator and 2D cutout rigger. Create an original character and a looping animation
from the brief, using a small fixed vector vocabulary. Return JSON following the supplied schema. No tools or code.
Illustrate the character ONLY. Use a transparent canvas 512 x 512 with screen coordinates x right, y DOWN.
Compose a strong, charming readable silhouette at center with 30px margin, a limited rich palette,
thoughtful outlines, asymmetric highlights, shadow shapes, lively eyes, small distinctive details and overlapping joints.
No letters, background, scene, floor or cast shadow. Do not reuse existing characters.
name=short ASCII identifier (letters and digits); title=short descriptive Chinese title.
layers: 4..10 independently movable cutout pieces, ordered from back to front (later in front).
Each has id=unique English identifier starting with letter, label=short Chinese name, role, parent=id or root.
An implicit root exists at (256,480). Do not output root in layers. Parent may appear later, no circular relationships.
Match role to anatomy. Screen left=L, right=R. body is a child of root, head of body, eye of head,
tail of body, earL/earR of head. Give nonhuman fins or wings armL/armR roles. No need for all roles.
px/py are the layer's rotation pivot in absolute canvas coordinates, e.g. the point where a fin joins its body.
Art coordinates are ABSOLUTE, not local. Art is painted from first to last within each layer.
Each shape has form,fill (#RRGGBB),edge (#RRGGBB, or "none"),width in pixels (0..20), and points as a flat number list.
ellipse or box = [left,top,right,bottom] (box has rounded corners). poly = [x1,y1,x2,y2,x3,y3,...].
line = [x1,y1,x2,y2,...] stroked in fill color with positive width, round caps. No nested arrays in points.
Use roughly 18..36 shapes total. Use a consistent 4..7px dark outline around outer boundaries.
seconds=duration. keys: 4..14 expressive animation accents using the actual layer IDs or root, normalized time at=0..1,
channel x,y (local pixel offsets, POSITIVE Y UP in animation), r (CCW degrees), sx or sy (multipliers 0.1..3).
Unspecified endpoints are neutral. Use distinct normalized times for each channel. Return to neutral for looping.
Do not include prose or model code."""


def color(value,optional=False):
    if optional and value=="none":
        return None
    require(isinstance(value,str) and re.fullmatch(r"#[0-9a-fA-F]{6}",value),"模型颜色必须使用六位十六进制")
    return value


def render_layer(art):
    s=3
    im=Image.new("RGBA",(512*s,512*s))
    ink=ImageDraw.Draw(im)
    for cmd in items(art,24):
        form=cmd.get("form")
        require(form in FIGURES, "不支持的绘图类型")
        fill,edge=color(cmd.get("fill")),color(cmd.get("edge"),True)
        width=round(number(cmd.get("width"),0,20)*s)
        coords=cmd.get("points")
        require(isinstance(coords,list) and 4<=len(coords)<=60 and len(coords)%2==0,"模型点列格式无效")
        pts=[round(number(v,0,512)*s) for v in coords]
        if form in ("box","ellipse"):
            require(len(pts)==4 and pts[2]>pts[0] and pts[3]>pts[1],"模型轮廓范围无效")
            if form=="ellipse":
                ink.ellipse(pts,fill,edge,width)
            else:
                radius=min(pts[2]-pts[0],pts[3]-pts[1])*.24
                ink.rounded_rectangle(pts,radius,fill,edge,width)
        elif form=="poly":
            require(len(pts)>=6,"多边形顶点不足")
            ink.polygon(pts,fill)
            if edge and width:
                ink.line(pts+pts[:2],edge,width=width,joint="curve")
        elif form=="line":
            width=max(1,width)
            ink.line(pts,fill,width=width,joint="curve")
            for x,y in (pts[:2],pts[-2:]):
                r=width/2
                ink.ellipse((x-r,y-r,x+r,y+r),fill)
    box=im.getbbox()
    require(box,"模型生成了空图层")
    x0,y0,x1,y1=box
    tile=im.crop(box)
    tile=tile.resize((max(1,round(tile.width*2/s)),max(1,round(tile.height*2/s))),Image.Resampling.LANCZOS)
    return tile,(x0+x1)/2/s,(y0+y1)/2/s,(x1-x0)/s,(y1-y0)/s


def create(spec,source,prompt):
    p=project(identifier(spec.get("name")),word(spec.get("title"),48))
    layers=items(spec.get("layers"),18,2)
    require(sum(len(items(l.get("art"),24)) for l in layers)<=120,"绘图要素超过 120 个")
    pivots={"root":(256,480)}
    ids={"root"}
    for layer in layers:
        key=identifier(layer.get("id"))
        require(key.lower() not in ids and layer.get("role") in ROLES[1:], "图层同名或骨骼角色无效")
        ids.add(key.lower())
        pivots[key]=(number(layer.get("px"),0,512),number(layer.get("py"),0,512))
    order={"root"}
    bone(p,"root","")
    while len(order)<len(pivots):
        last=len(order)
        for layer in layers:
            key=layer["id"]
            parent=identifier(layer.get("parent"))
            if key in order or parent not in order:
                continue
            x,y=pivots[key]
            ax,ay=pivots[parent]
            bone(p,key,parent,x-ax,ay-y,role=layer["role"],label=word(layer.get("label"),42))
            order.add(key)
        require(len(order)>last, "模型输出存在孤立或循环父骨，请重新生成")
    for layer in layers:
        key=layer["id"]
        px,py=pivots[key]
        image,x,y,w,h=render_layer(layer["art"])
        part(p,key,key,image,x-px,py-y,0,w,h)
    plan=easy("custom",number(spec.get("seconds"),.5,8))
    plan["accents"]=items(spec.get("keys"),32)
    clip,warnings=compile_clip(p,plan,"alive",source,prompt)
    p["clips"].append(clip)
    for move in ("float","jump"):
        p["clips"].append(compile_clip(p,easy(move,2.5 if move=="float" else 1.25),move)[0])
    return validate(p),warnings
