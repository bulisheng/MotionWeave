"""App onboarding art, responsive web hero, portrait cover, icon sets and nine-slice surfaces."""
import html
import io
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont
from studio.rig import require,word,identifier,number,encode_png,b64,decode_image
from studio.motion import obj,enum
from studio.pack import dumps
from .world_export import zip_bytes
from . import scene,paint,illustration

FORMAT='mw-board-2'
SIZES={"web":(1440,860),"app":(390,844),"poster":(1080,1440),"icon":(1024,1024)}
PALETTE={
 "lake":("#ecf2e9","#143e39","#21745e","#ffbb52","#f9ffed"),
 "plum":("#221d36","#fff4e2","#fbb866","#9189ff","#211e32"),
 "apricot":("#fff2dd","#532921","#ac3923","#f99b45","#fff7e8"),
 "blue":("#e5effa","#152e50","#275bc5","#8bcaea","#fffdf0"),
 "mono":("#f4f1ed","#202223","#282828","#eebb57","#fcf7ed")}
DEFAULT={"brand":"青屿","overline":"山谷漫游计划","title1":"给自己一座","title2":"会呼吸的小岛","description":"漫步云海，点亮山间灯火。把喜欢的风景收进自己的口袋。","button":"探索小岛","palette":"lake","subject":"jade","layout":"split"}
PRESETS={"lake":DEFAULT,
         "plum":dict(DEFAULT,brand="栖夜",title1="借一盏月光",title2="游过云海",overline="云上夜游季",palette="plum",subject="night",button="走进夜色"),
         "blue":dict(DEFAULT,brand="见山",title1="第一场雪",title2="落在掌心",overline="雪国小站",palette="blue",subject="snow",button="去看雪",description="沿着松林向前，去风车旁听一场雪。"),
         "apricot":dict(DEFAULT,brand="枫信",title1="从山的那边",title2="寄来秋天",overline="秋日风物集",palette="apricot",subject="ember",button="收下秋天",description="踏过木桥，穿过红叶，收藏风车镇的秋日来信。")}
PROMPT="""You are an art director for mobile onboarding and website banners. Return only JSON.
Write original natural Simplified Chinese copy and avoid invented performance numbers, urgency, offers or prices.
brand 2-6 characters, overline 4-10, title1 and title2 are two halves of one engaging headline, each 2-8 characters,
description is one line of clear benefit 15-34 characters, button is a verb phrase 2-6 characters.
palette lake=light sage, plum=navy night and amber, blue=ice, apricot=warm orange, mono=neutral.
subject chooses the diorama jade=green, dawn=sakura, night, snow, ember=autumn. layout split or centered.
Subject can later be replaced with user artwork. No tools or links."""


def schema():
    fields={k:{"type":"string"} for k in ("brand","overline","title1","title2","description","button")}
    return obj(**fields,palette=enum(*PALETTE),subject=enum(*scene.THEMES),layout=enum("split","centered"))


def make(plan=None):
    return validate({"format":FORMAT,"name":"KeyVisual","title":"品牌画板",**DEFAULT,**(plan or {})})


def validate(b):
    require(isinstance(b,dict) and b.get("format")==FORMAT,"请选择织动画板")
    out=dict(format=FORMAT,name=identifier(b['name']),title=word(b["title"],40))
    for key,n in (("brand",18),("overline",36),("title1",22),("title2",22),("description",100),("button",16)):
        out[key]=word(b[key],n)
    for k,allowed in (("palette",tuple(PALETTE)),("subject",tuple(scene.THEMES)),("layout",("split","centered"))):
        require(b[k] in allowed,"画板布局或颜色无效")
        out[k]=b[k]
    if b.get("image"):
        im=decode_image(b["image"])
        require(max(im.size)<=2500 and im.getbbox(),"主视觉尺寸过大或全透明")
        out["image"]=b["image"]
    if b.get('illustration'):
        out['illustration']=illustration.validate(b['illustration'])
    out["scale"]=number(b.get("scale",1),.45,1.5)
    from artroom import layout
    return layout.validate_board(b,out)


@lru_cache(maxsize=8)
def diorama(name):
    s=scene.make(scene.PRESETS[name])
    tex=paint.compose(s,only={"land","props"})
    return tex.crop(tex.getbbox())


@lru_cache(maxsize=6)
def _canvas_art(serialized,medium,inks,size):
    # Process-local only. Keys never contain the user's notes, reference image or file paths.
    import json
    from artroom import drawing,brief
    settings=brief.template("Artwork","web",medium,"","","",list(inks),["Base","","","","",""])
    im,_=drawing.render(json.loads(serialized),settings,size)
    return im.crop(im.getbbox())


def illustration_image(data,d,size):
    # Return a copy so an editor resizing a thumbnail cannot change the next proof.
    return _canvas_art(dumps(data),d['medium'],tuple(d['colors']),size).copy()


def picture(b):
    if b.get('drawing'):
        return illustration_image(b['drawing'],b['brief'],1152)
    if b.get("image"):
        im=decode_image(b["image"])
        return im.crop(im.getbbox())
    if b.get('illustration'):
        im,_=illustration.draw(b['illustration']);return im.crop(im.getbbox())
    return diorama(b['subject'])


@lru_cache(maxsize=220)
def font(size,bold=False):
    for f in (("C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc"),
              "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc","DejaVuSans.ttf"):
        try:return ImageFont.truetype(f,size=max(1,int(size)))
        except OSError:pass
    return ImageFont.load_default(size=max(1,int(size)))


class Canvas:
    """The same positions drive raster and editable SVG output."""
    def __init__(self,w,h,scale,paper):
        self.w,self.h,self.s=w,h,scale
        self.im=Image.new("RGBA",(round(w*scale),round(h*scale)),paper)
        self.d=ImageDraw.Draw(self.im)
        self.svg=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
                  f'<rect width="{w}" height="{h}" fill="{paper}"/>']
        self.labels=[]
    def coords(self,*values):return [round(n*self.s) for n in values]
    def rect(self,x,y,w,h,c,r=0):
        self.d.rounded_rectangle(self.coords(x,y,x+w,y+h),round(r*self.s),fill=c)
        self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{c}"/>')
    def circle(self,x,y,r,c):
        self.d.ellipse(self.coords(x-r,y-r,x+r,y+r),fill=c)
        self.svg.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{c}"/>')
    def line(self,pts,c,w=2):
        self.d.line([tuple(self.coords(x,y)) for x,y in pts],fill=c,width=max(1,round(w*self.s)),joint='curve')
        values=' '.join(f'{x},{y}' for x,y in pts)
        self.svg.append(f'<polyline points="{values}" stroke="{c}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round" fill="none"/>')
    def poly(self,pts,c):
        self.d.polygon([tuple(self.coords(x,y)) for x,y in pts],fill=c)
        values=' '.join(f'{x},{y}' for x,y in pts)
        self.svg.append(f'<polygon points="{values}" fill="{c}"/>')
    def art(self,im,cx,cy,w,h):
        ratio=min(w/im.width,h/im.height)
        w,h=max(1,round(im.width*ratio)),max(1,round(im.height*ratio))
        left,top=round(cx-w/2),round(cy-h/2)
        copy=im.resize(tuple(self.coords(w,h)),Image.Resampling.LANCZOS)
        self.im.alpha_composite(copy,tuple(self.coords(left,top)))
        self.svg.append(f'<image id="hero" x="{left}" y="{top}" width="{w}" height="{h}" href="data:image/png;base64,{b64(im)}"/>')
    def text(self,text,x,y,maxw,size,c,bold=True,center=False):
        while size>7 and font(round(size*self.s),bold).getlength(text)>maxw*self.s:size-=1
        ft=font(round(size*self.s),bold)
        width=ft.getlength(text)/self.s
        if center:x-=width*.5
        self.d.text(tuple(self.coords(x,y)),text,font=ft,fill=c,anchor="lt")
        t=html.escape(text)
        weight=700 if bold else 400
        self.svg.append(f'<text x="{x:.2f}" y="{y+size*.87:.2f}" font-family="Microsoft YaHei, PingFang SC, sans-serif" font-size="{size}" font-weight="{weight}" fill="{c}">{t}</text>')
        self.labels.append([text,x,y,width,size])
        return size
    def wrap(self,text,x,y,w,size,c,center=False):
        src=text
        while True:
            lines=[];line=''
            for ch in src:
                if line and font(round(size*self.s)).getlength(line+ch)>w*self.s:
                    lines.append(line);line=''
                line+=ch
            if line:lines.append(line)
            if len(lines)<=3 or size<=8:break
            size-=1
        for i,l in enumerate(lines):self.text(l,x,y+1.52*size*i,w,size,c,False,center)
    def svg_bytes(self):
        parts=self.svg
        if hasattr(self,'svg_image'):
            index,image=self.svg_image
            parts=list(parts)
            parts[index]=parts[index].replace('__MW_ART__',b64(image))
        return ('\n'.join(parts)+'\n</svg>').encode('utf8')


def tint(a,b,k):return '#%02x%02x%02x'%paint.mix(a,b,k)

def star(draw,x,y,r,c):
    draw.poly([(x,y-r),(x+r*.25,y-r*.23),(x+r,y),(x+r*.25,y+r*.23),
               (x,y+r),(x-r*.25,y+r*.23),(x-r,y),(x-r*.25,y-r*.23)],c)


def logo(d,x,y,r,fill,ink,sun):
    d.circle(x,y,r,fill)
    d.circle(x+r*.29,y-r*.27,r*.235,sun)
    d.poly([(x-.83*r,y+.34*r),(x-.21*r,y-r*.52),(x+.5*r,y+.34*r)],ink)
    d.poly([(x-r*.17,y+.34*r),(x+r*.32,y-r*.19),(x+.81*r,y+.34*r)],ink)
    d.line([(x-.38*r,y+.54*r),(x+.39*r,y+.54*r)],sun,.095*r)


def cta(d,b,x,y,w,h,c,text):
    d.rect(x,y,w,h,c,h/2)
    d.text(b["button"],x+h*.39,y+h*.29,w-h*1.5,round(h*.36),text)
    end=x+w-h*.36
    d.line([(end-h*.4,y+h*.5),(end,y+h*.5)],text,h*.051)
    d.line([(end-h*.18,y+h*.33),(end,y+h*.5),(end-h*.18,y+h*.68)],text,h*.05)


def render(b,kind="web",scale=1,source=None):
    require(kind in SIZES and scale in (1,2,3),"未知画板比例")
    art=picture(b) if source is None else source
    if 'brief' in b:
        from artroom import layout
        return layout.design(b,kind,scale,art)
    w,h=SIZES[kind]
    bg,fg,accent,spot,label=PALETTE[b["palette"]]
    dim=tint(bg,fg,.66);line=tint(bg,fg,.18)
    d=Canvas(w,h,scale,bg)
    if kind=="icon":
        d.rect(0,0,1024,1024,accent)
        if b.get('image') or b.get('illustration'):
            d.art(art,512,512,818,818)
        else:
            logo(d,512,518,454,accent,label,spot)
            star(d,224,261,61,spot)
            star(d,844,493,45,spot)
        return d
    def badge(x,y,r):
        if b.get("illustration") or b.get('image'):
            d.circle(x,y,r,accent)
            d.art(art,x,y,r*1.68,r*1.68)
        else:
            logo(d,x,y,r,accent,label,spot)
    if kind=="web":
        badge(105,75,27)
        d.text(b['brand'],151,59,360,29,fg)
        d.text(b['overline'],1202,63,316,19,dim,False,True)
        d.line([(77,133),(1360,133)],line,1.5)
        if b["layout"]=="split":
            d.circle(994,442,292,tint(bg,spot,.41))
            for k in range(3):
                d.line([(696,516+k*13),(1334,516+k*13)],tint(bg,spot,.28),1.5)
            star(d,715,261,29,accent)
            star(d,1310,334,20,spot)
            star(d,1246,654,18,fg)
            d.art(art,995,445,min(800,743*b["scale"]),min(607,531*b["scale"]))
            d.rect(84,217,42,5,accent,2)
            d.text(b['overline'],140,208,390,19,accent)
            d.text(b["title1"],79,276,534,85,fg)
            d.text(b["title2"],79,381,534,85,fg)
            d.wrap(b['description'],84,512,472,22,dim)
            cta(d,b,84,650,227,68,accent,label)
        else:
            d.circle(720,479,253,tint(bg,spot,.4))
            d.text(b["title1"]+'，'+b["title2"] if b['title1'][-1] not in '，。？！：,.' and max(map(ord,b['title1']))>127 else b['title1']+' '+b['title2'],720,166,1224,66,fg,True,True)
            d.text(b["description"],720,262,1070,21,dim,False,True)
            d.art(art,720,487,895,348)
            star(d,350,395,36,accent);star(d,1066,497,39,spot)
            cta(d,b,600,697,240,61,accent,label)
        d.line([(77,793),(1360,793)],line,1.5)
        d.text(b['brand'],87,812,350,16,dim)
        for i in range(5):d.circle(1210+i*30,820,7,[bg,fg,accent,spot,label][i])
    elif kind=="app":
        badge(43,62,17)
        d.text(b['brand'],70,50,211,20,fg)
        d.text(b['overline'],310,56,101,11,dim,False,True)
        d.circle(195,261,141,tint(bg,spot,.42))
        star(d,62,158,13,accent)
        star(d,319,358,17,spot)
        star(d,340,192,9,fg)
        d.art(art,195,267,min(380,350*b['scale']),min(325,276*b["scale"]))
        center=b["layout"]=="centered";cx=195 if center else 31
        d.text(b['title1'],cx,455,328,41,fg,True,center)
        d.text(b['title2'],cx,510,328,41,fg,True,center)
        d.wrap(b["description"],cx,585,317,16,dim,center)
        cta(d,b,30,708,330,59,accent,label)
        d.rect(134,817,122,4,tint(fg,bg,.2),2)
    else:
        badge(91,89,36)
        d.text(b["brand"],145,68,502,37,fg)
        d.text(b["overline"],846,78,327,24,dim,False,True)
        d.circle(540,815,433,tint(bg,spot,.42))
        star(d,153,580,41,accent);star(d,963,932,45,spot)
        d.text(b["title1"],540,175,933,112,fg,True,True)
        d.text(b["title2"],540,302,937,112,fg,True,True)
        d.art(art,540,797,min(1050,1000*b["scale"]),min(696,626*b["scale"]))
        d.text(b["description"],540,1191,900,27,dim,False,True)
        cta(d,b,363,1282,354,86,accent,label)
    return d


def bytes_for(im,fmt):
    f=io.BytesIO()
    if fmt=="WEBP":im.save(f,format=fmt,quality=92,method=4)
    else:im.save(f,format=fmt)
    return f.getvalue()


def panel(b):
    _,_,color,_,_=PALETTE[b["palette"]]
    if b.get('brief'):color=b['brief']['colors'][2]
    img=Image.new("RGBA",(130,66))
    draw=ImageDraw.Draw(img)
    draw.rounded_rectangle((1,1,128,64),radius=22,fill=color)
    for line in ((31,0,98,0),(0,27,0,38),(25,65,104,65),(129,11,129,54)):
        draw.line(line,fill="#000000",width=1)
    return img


def package(b):
    b=validate(b)
    photo=picture(b)
    out={"design.mwboard.json":dumps(b),"media/subject.png":encode_png(photo)}
    if b.get('drawing'):
        from artroom import drawing
        _,svg=drawing.render(b['drawing'],b['brief'],512)
        out['media/illustration.svg']=svg
        out['media/illustration.json']=dumps(b['drawing'])
    if b.get("illustration"):
        _,svg=illustration.draw(b["illustration"],512)
        out["media/illustration.svg"]=svg
        out["media/illustration.json"]=dumps(b["illustration"])
    for kind in SIZES:
        d=render(b,kind,1,photo)
        out[kind+"/design.svg"]=d.svg_bytes()
        out[kind+"/preview.png"]=encode_png(d.im)
        if kind=="web":
            out["web/hero.webp"]=bytes_for(d.im,"WEBP")
        if kind=="app":
            for k in (2,3):out[f'app/onboarding@{k}x.png']=encode_png(render(b,"app",k,photo).im)
        if kind=="icon":
            out["ios/AppIcon-1024.png"]=encode_png(d.im.convert('RGB'))
            for variant,size in (("mdpi",48),("hdpi",72),("xhdpi",96),("xxhdpi",144),("xxxhdpi",192)):
                out[f"android/mipmap-{variant}/ic_launcher.png"]=encode_png(d.im.resize((size,size),Image.Resampling.LANCZOS))
            for side in (32,180,512):
                out[f"web/icon-{side}.png"]=encode_png(d.im.resize((side,side),Image.Resampling.LANCZOS))
    out["android/drawable-xhdpi/button.9.png"]=encode_png(panel(b))
    from artroom import layout
    colors=dict(zip(('paper','ink','accent','spot','on-accent'),layout.tokens(b) if 'brief' in b else PALETTE[b['palette']]))
    out["tokens.json"]=dumps(dict(colors=colors,sizes=SIZES,strings={k:b[k] for k in ("brand","overline","title1","title2","description","button")}))
    out["web/tokens.css"]=":root{"+"".join('--'+key+':'+value+';' for key,value in colors.items())+"}"
    strings={key:html.escape(b[key]) for key in ("brand","overline","title1","title2","description","button")}
    out['web/index.html']=layout.interactive(b,photo) if 'brief' in b else SITE.format(**strings,layout=b['layout'])
    return zip_bytes(out)


SITE="""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{brand} · {overline}</title>
<link rel="stylesheet" href="tokens.css"><link rel="icon" href="icon-32.png">
<style>
*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);color:var(--ink);font-family:system-ui,"Microsoft YaHei",sans-serif}}
header,main{{width:min(90%,1320px);margin:auto}}header{{display:flex;align-items:center;gap:14px;padding:32px 0;border-bottom:1px solid color-mix(in srgb,var(--ink) 15%,transparent)}}
header b{{font-size:23px}}header span{{margin-left:auto}}header img{{border-radius:50%}}main{{display:grid;grid-template-columns:45% 55%;min-height:75vh;align-items:center;padding:35px 0;gap:0}}
h1{{font-size:clamp(34px,5vw,82px);letter-spacing:-.05em;line-height:1.24;margin:.35em 0}}p{{font-size:19px;line-height:1.75;max-width:26em;opacity:.8}}
a{{display:inline-block;margin-top:18px;color:var(--on-accent);background:var(--accent);border-radius:48px;padding:18px 32px;text-decoration:none;font-weight:bold}}
figure{{display:grid;place-items:center;margin:0;position:relative;min-height:380px}}figure:before{{content:"";position:absolute;width:78%;aspect-ratio:1;border-radius:50%;background:var(--spot);opacity:.36;z-index:-1}}
figure img{{width:100%;max-height:65vh;object-fit:contain}}.centered{{display:flex;flex-direction:column;text-align:center}}.centered p{{margin:auto}}.centered figure{{width:min(760px,90%);margin-top:32px}}
@media(max-width:760px){{header{{padding:20px 0;font-size:12px}}main,.centered{{display:flex;flex-direction:column-reverse;align-items:center;text-align:center;gap:24px}}figure,.centered figure{{min-height:260px;width:100%}}p{{font-size:16px}}h1{{font-size:clamp(31px,9vw,54px)}}}}
</style><header><img src="icon-180.png" width="46" alt=""><b>{brand}</b><span>{overline}</span></header>
<main class="{layout}"><section><h1>{title1}<br>{title2}</h1><p>{description}</p>
<a href="../poster/preview.png">{button}　→</a></section>
<figure><img src="../media/subject.png" alt="{brand} · {overline}"></figure></main></html>"""
