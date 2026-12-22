"""Structured art instructions shared between safe SVG paths and transparent raster assets."""
from __future__ import annotations
import html,re
from PIL import Image,ImageDraw
from studio.rig import word,require,number,items,identifier
from studio.motion import obj,array,enum,num

FIGURES=("ellipse","rounded","polygon","stroke","curve","disc")
SYNTAX="""Draw a polished original app illustration as editable vector geometry on a transparent 512x512 canvas.
Only JSON. No code or tools. Do not draw any letters, typography, logos from existing brands or watermarks.
Use 18-40 deliberate shapes in back-to-front order, 30px margin and a strong readable silhouette at 64px.
Choose a limited coherent color palette. Design hierarchy with a main object, secondary detail, soft flat cast shadow,
overlapping planes, counter-shapes, a small asymmetric highlight, distinctive accents. Use rounded forms.
id is a unique ASCII word (no spaces), title is a brief Chinese label.
Shapes: form=ellipse or rounded use [left,top,right,bottom] and radius in pixels.
disc uses [centerX,centerY,radius]. polygon and stroke use [x1,y1,x2,y2,...]. Stroke has round joins and ends.
curve is an open cubic Bezier, exactly [x0,y0,x1,y1,x2,y2,x3,y3]. Stroke/curve use fill color as pen, width>0.
All other forms are filled using fill and optionally edged with edge (#RRGGBB) and width, or edge 'none' with width 0.
Use literal hexadecimal 6-digit colors. Positive Y DOWN. Do not put the illustration in a large background tile.
No markdown. Only the fields in the specified schema."""


def schema():
    shape=obj(form=enum(*FIGURES),fill={"type":"string"},edge={"type":"string"},width=num(0,55),
              radius=num(0,180),points=array(num(0,512),3,72))
    return obj(id={"type":"string"},title={"type":"string"},shapes=array(shape,3,64))


def validate(value):
    output=dict(id=identifier(value["id"]),title=word(value["title"],36),shapes=[])
    for shape in items(value['shapes'],64,3):
        kind=shape["form"]
        require(kind in FIGURES,"图形指令不受支持")
        pen=shape["fill"];edge=shape["edge"]
        require(re.fullmatch('#[0-9a-fA-F]{6}',pen) and (edge=='none' or re.fullmatch('#[0-9a-fA-F]{6}',edge)),
                "颜色需要使用 #RRGGBB")
        coords=shape["points"]
        require(type(coords) is list and 3<=len(coords)<=72,"点列超出范围")
        coords=[number(x,0,512) for x in coords]
        if kind=="disc":
            require(len(coords)==3 and coords[2]>0,"圆形参数无效")
        elif kind in ("rounded","ellipse"):
            require(len(coords)==4 and coords[0]<coords[2] and coords[1]<coords[3],"矩形边界无效")
        elif kind=="curve":
            require(len(coords)==8,"曲线需要四个点")
        else:require(len(coords)%2==0 and len(coords)>=(6 if kind=="polygon" else 4),"折线顶点不足")
        output['shapes'].append(dict(form=kind,points=coords,fill=pen,edge=edge,
            width=number(shape["width"],0,55),radius=number(shape["radius"],0,180)))
    return output


def draw(value,size=1200):
    a=validate(value)
    pixels=size*2
    factor=pixels/512
    im=Image.new("RGBA",(pixels,pixels))
    pen=ImageDraw.Draw(im)
    svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">',
         '<title>'+html.escape(a["title"])+'</title>']
    for k,part in enumerate(a['shapes']):
        form=part["form"]
        coords=part["points"]
        color=part['fill'];edge=part['edge']
        fill=edge if edge!='none' else None
        width=round(part["width"]*factor)
        p=[n*factor for n in coords]
        attrs=f'id="p{k}" fill="{color}" stroke="{edge}" stroke-width="{part["width"]}" stroke-linejoin="round"'
        if form=="rounded":
            x,y,u,v=coords;r=min(part['radius'],(u-x)/2,(v-y)/2)
            pen.rounded_rectangle(p,radius=r*factor,fill=color,outline=fill,width=width)
            svg.append(f'<rect x="{x}" y="{y}" width="{u-x}" height="{v-y}" rx="{r}" {attrs}/>')
        elif form in ("disc","ellipse"):
            if form=="disc":
                x,y,r=coords;rx=ry=r
                p=[(x-r)*factor,(y-r)*factor,(x+r)*factor,(y+r)*factor]
            else:
                x,y=(coords[0]+coords[2])/2,(coords[1]+coords[3])/2
                rx,ry=(coords[2]-coords[0])/2,(coords[3]-coords[1])/2
            pen.ellipse(p,fill=color,outline=fill,width=width)
            svg.append(f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" {attrs}/>')
        elif form=="polygon":
            pen.polygon(p,fill=color)
            if fill and width:pen.line(p+p[:2],fill,width=width,joint="curve")
            points=' '.join(map(str,coords))
            svg.append(f'<polygon points="{points}" {attrs}/>')
        else:
            if form=='curve':
                def pt(t,j):
                    return p[j]*(1-t)**3+3*p[j+2]*t*(1-t)**2+3*p[j+4]*t*t*(1-t)+p[j+6]*t**3
                p=[pt(n/64,j) for n in range(65) for j in (0,1)]
                cmd=f'M {coords[0]} {coords[1]} C '+" ".join(map(str,coords[2:]))
            else:cmd='M '+' '.join(map(str,coords))
            width=max(width,1)
            pen.line(p,color,width,joint="curve")
            for x,y in (p[:2],p[-2:]):
                r=width/2
                pen.ellipse((x-r,y-r,x+r,y+r),color)
            svg.append(f'<path id="p{k}" d="{cmd}" fill="none" stroke="{color}" stroke-width="{max(.2,part["width"])}" stroke-linejoin="round" stroke-linecap="round"/>')
    svg.append("</svg>")
    return im.resize((size,size),Image.Resampling.LANCZOS),'\n'.join(svg)
