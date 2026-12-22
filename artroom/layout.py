"""Content-led compositions, shared by exported SVG, PNG and local interactive HTML."""
import html
import io
import math
from functools import lru_cache
from PIL import Image,ImageFont,ImageDraw
from studio.rig import require,number,b64
from . import brief,drawing

LAYOUTS={"folio":"图文对开","cover":"满幅图版","utility":"任务优先"}
ACTIONS={"subject":"查看主图","timer":"专注计时","poster":"查看海报","none":"不设按钮"}


def validate_board(doc,out):
    if "brief" in doc:
        out["brief"]=brief.validate(doc["brief"])
        out["composition"]=doc.get("composition","folio")
        out["action"]=doc.get("action","subject")
        require(out["composition"] in tuple(LAYOUTS) and out["action"] in tuple(ACTIONS),"请选择有效构图和动作")
        mins=number(doc.get('minutes',25),1,90)
        require(type(mins) is int,"时长请使用整数分钟")
        out["minutes"]=mins
        if doc.get("drawing"):
            require(not (doc.get("image") or doc.get("illustration")),"主图来源冲突")
            out["drawing"]=drawing.sanitize(doc['drawing'],'keys' in doc['drawing'])
        if "origin" in doc:out['origin']=brief.line(doc['origin'],80)
        if doc.get("sourcePose") and out.get("image"):
            from studio.rig import identifier
            from toolkit.library import validate_id
            src=doc['sourcePose']
            require(type(src.get('revision')) is int and 1<=src['revision']<10000000,"来源版本错误")
            out["sourcePose"]=dict(id=validate_id(src['id']),revision=src['revision'],
                                   clip=identifier(src['clip']),position=number(src['position'],0,1))
        if doc.get('placeholder') is True:out['placeholder']=True
        if doc.get('iconLayers'):
            keys={row['id'] for row in out.get('drawing',{}).get('layers',[])}
            selected=doc["iconLayers"]
            require(type(selected) is list and set(selected)<=keys and len(selected)<=14,"图标层选择失效")
            out["iconLayers"]=list(dict.fromkeys(selected))
    return out


def luminance(c):
    rgb=[int(c[i:i+2],16)/255 for i in (1,3,5)]
    return sum(w*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4) for w,v in zip((.2126,.7152,.0722),rgb))


def contrast(a,b):
    x,y=sorted((luminance(a),luminance(b)))
    return (y+.05)/(x+.05)


def tokens(doc):
    paper,ink,accent,spot=doc['brief']['colors']
    label=max([ink,paper,"#FFFFFF","#111111"],key=lambda c:contrast(c,accent))
    if contrast(paper,accent)>4.5:label=paper
    elif contrast(ink,accent)>4.5:label=ink
    return paper,ink,accent,spot,label


def readable(col,bg,backup,minimum=4.5):
    return col if contrast(col,bg)>=minimum else backup


@lru_cache(maxsize=172)
def face(ft,sz):
    fonts={"book":("STZHONGS.TTF","simsun.ttc"),"title":("msyhbd.ttc","simhei.ttf"),"pen":("STKAITI.TTF","simkai.ttf"),
           "body":("msyh.ttc","Deng.ttf"),"digits":("bahnschrift.ttf","arialbd.ttf")}
    for name in (*["C:/Windows/Fonts/"+f for f in fonts[ft]],"/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc","DejaVuSans.ttf"):
        try:return ImageFont.truetype(name,sz)
        except OSError:pass
    return ImageFont.load_default(size=sz)


def draw_label(d,value,x,y,limit,size,color,ft="body",align="left",slot="",inkpad=0):
    s=d.s
    size=round(size)
    while size>7 and face(ft,round(size*s)).getlength(value)>limit*s:size-=1
    f=face(ft,round(size*s))
    width=f.getlength(value)/s
    if align=="center":x-=width/2
    if align=="right":x-=width
    stroke=round(inkpad*s)
    d.d.text(d.coords(x,y),value,font=f,anchor='lt',fill=color,stroke_width=stroke,stroke_fill=color)
    d.labels.append([value,x,y,width,size])
    family={"book":"STZhongsong, SimSun, serif","pen":"STKaiti, KaiTi, serif","digits":"Bahnschrift, Arial, sans-serif"}.get(ft,"Microsoft YaHei, PingFang SC, sans-serif")
    tag=' data-field="'+slot+'"' if slot else ""
    baseline=f.getbbox(value,anchor="ls")
    ybase=y-baseline[1]/s
    thick=f' stroke="{color}" stroke-width="{2*inkpad}" paint-order="stroke"' if inkpad else ""
    d.svg.append(f'<text{tag} x="{x:.3f}" y="{ybase:.3f}" fill="{color}" font-family="{family}" font-size="{size}" font-weight="{700 if ft=="title" else 400}" textLength="{width:.3f}" lengthAdjust="spacingAndGlyphs"{thick}>{html.escape(value)}</text>')
    return size


def paragraph(d,text,x,y,maxw,sz,col,rows=3,align='left'):
    for n in range(sz,7,-1):
        parts=[];line=''
        f=face("body",round(n*d.s))
        for char in text:
            if line and f.getlength(line+char)>maxw*d.s:
                if char in "，。！？、：；,!?." and len(line)>1:
                    parts.append(line[:-1]);line=line[-1]
                else:parts.append(line);line=""
            line+=char
        if line:parts.append(line)
        if len(parts)<=rows:break
    for j,l in enumerate(parts):
        draw_label(d,l,x,y+j*n*1.56,maxw,n,col,'body',align,'description')


def button(d,b,x,y,w,h,ink,bg,accent,label,plain=False):
    if b["action"]=="none":return
    d.cta=[x,y,w,h]
    if plain:
        draw_label(d,b["button"],x,y+h*.24,w-h*1.12,h*.4,ink,"title",slot='button')
        d.line([(x,y+h-1),(x+w,y+h-1)],ink,2)
        pen=ink
    else:
        d.rect(x,y,w,h,accent,2 if b['brief']['medium']!="cel" else 8)
        draw_label(d,b['button'],x+h*.4,y+h*.287,w-h*1.7,h*.382,label,'title',slot='button')
        pen=label
    end=x+w-h*(.12 if plain else .34)
    mid=y+h*.475
    if b['action']=="timer":d.poly([(end-h*.23,mid-h*.144),(end,mid),(end-h*.23,mid+h*.144)],pen)
    else:
        d.line([(end-h*.34,mid+h*.15),(end,mid-h*.17),(end,mid+h*.115)],pen,h*.04)
        d.line([(end-h*.31,mid-h*.17),(end,mid-h*.17)],pen,h*.04)


def ticks(d,x,y,w,c,sz):
    for i in range(13):
        dx=x+w*i/12
        d.line([(dx,y),(dx,y+sz*(1 if i%3==0 else .45))],c,1.5)


def hero(d,im,rect,scale,medium=None):
    x,y,w,h=rect
    ratio=min(w/im.width,h/im.height)*scale
    aw,ah=max(1,round(im.width*ratio)),max(1,round(im.height*ratio))
    l=round(x+(w-aw)/2);t=round(y+(h-ah)/2)
    d.hero=(l,t,aw,ah)
    stage=im.resize((round(aw*d.s),round(ah*d.s)),Image.Resampling.NEAREST if medium=='pixel' else Image.Resampling.LANCZOS)
    d.im.alpha_composite(stage,(round(l*d.s),round(t*d.s)))
    smooth=' style="image-rendering:pixelated"' if medium=='pixel' else ''
    d.svg_image=(len(d.svg),im)
    d.svg.append(f'<image id="artwork" x="{l}" y="{t}" width="{aw}" height="{ah}" href="data:image/png;base64,__MW_ART__"{smooth}/>')


def design(b,kind,scale,im):
    from toolkit.board import Canvas,tint,SIZES
    medium=b["brief"]["medium"]
    width,height=SIZES[kind]
    paper,ink,accent,spot,button_color=tokens(b)
    d=Canvas(width,height,scale,paper)
    d.cta=None;d.hero=None
    emphasis=readable(accent,paper,ink,3.2)
    quiet=readable(tint(ink,paper,.23),paper,ink)
    rule=tint(ink,paper,.56)
    family=b["composition"]
    typeface={"press":"book","pen":"pen","cel":"title","pixel":"title"}[medium]
    weight={"press":1.2,"pen":.8,"cel":0,"pixel":0}[medium]
    s=b["scale"]
    timer=b["action"]=='timer'
    if kind=='icon':
        # Choose contrast against the actual subject. No decorative stars or backing disc.
        d.rect(0,0,width,height,paper)
        if b.get('iconLayers') and b.get("drawing"):
            art=dict(b["drawing"])
            art.pop("keys",None)
            art['layers']=[r for r in art['layers'] if r['id'] in b['iconLayers']]
            from toolkit.board import illustration_image
            im=illustration_image(art,b['brief'],1024)
        hero(d,im,(75,75,874,874),min(s,1.06),medium)
        return d

    def mast(x,y,maxw,mark_size=26):
        # A functional imprint, never a second miniature of the hero.
        if medium=="press":
            d.rect(x,y,mark_size,mark_size,accent)
            for i in range(3):
                d.line([(x+mark_size*(.14+.26*i),y+.74*mark_size),(x+mark_size*(.34+.26*i),y+.22*mark_size)],button_color,max(1,mark_size*.064))
        elif medium=="pen":
            d.poly([(x,y),(x+mark_size*.85,y),(x+mark_size*.85,y+mark_size),(x+mark_size*.41,y+mark_size*.73),(x,y+mark_size)],accent)
        elif medium=="pixel":
            d.rect(x+mark_size*.26,y,mark_size*.5,mark_size,accent)
            d.rect(x,y+mark_size*.26,mark_size,mark_size*.5,accent)
            d.rect(x+mark_size*.36,y+.36*mark_size,mark_size*.28,mark_size*.28,paper)
        else:
            d.poly([(x,y+mark_size),(x+mark_size*.5,y),(x+mark_size,y+mark_size)],ink)
            d.rect(x+.67*mark_size,y,mark_size*.32,mark_size*.32,accent)
        draw_label(d,b["brand"],x+mark_size*1.35,y+1,maxw,mark_size*.88,ink,'title',slot="brand")

    def titles(x,y,w,size,lead,align='left'):
        f=face(typeface,round(size*d.s))
        n=max(f.getlength(b[k]) for k in ("title1","title2"))/d.s
        fitted=max(10,min(size,math.floor(size*w/max(n,1))))
        for i,k in enumerate(("title1","title2")):
            col=ink if i==0 or family=="utility" else emphasis
            draw_label(d,b[k],x,y+i*lead,w,fitted,col,typeface,align,k,min(weight*size/80,2))
    def dial(x,y,w,h,align='left'):
        draw_label(d,f"{b['minutes']:02d}:00",x,y,w,h,ink,'digits',align,'timer')
    if kind=='web':
        if family=='cover':
            mast(62,48,442,28)
            draw_label(d,b['overline'],64,110,480,19,quiet,slot="overline")
            hero(d,im,(45,109,965,705),s,medium)
            a,b2=b['title1'],b['title2']
            if all(2<=len(q)<=7 and all('\u3400'<=c<='\u9fff' for c in q) for q in (a,b2)):
                for j,name in enumerate((a,b2)):
                    sz=min(74,440//len(name))
                    for i,c in enumerate(name):
                        draw_label(d,c,1285-103*j,65+j*43+i*(sz+8),88,sz,ink if not j else emphasis,'book','center','title'+str(j+1),.9)
                d.line([(1354,71),(1354,526)],rule,1.7)
            else:
                titles(1040,191,326,78,92)
            paragraph(d,b['description'],1048,560,313,19,quiet,3)
            if timer:dial(1050,665,264,37)
            button(d,b,1048,735,295,58,ink,paper,accent,button_color,True)
        elif family=='utility':
            mast(88,62,422,30)
            draw_label(d,b["overline"],1350,69,617,20,quiet,align='right',slot="overline")
            d.line([(88,131),(1352,131)],rule,1.4)
            if timer:
                dial(82,205,598,174)
                ticks(d,93,369,499,accent,15)
                draw_label(d,b["title1"],90,445,240,44,ink,"title",slot="title1")
                draw_label(d,b["title2"],350,445,270,44,emphasis,"title",slot="title2")
            else:titles(87,228,501,88,111)
            paragraph(d,b["description"],93,535,505,22,quiet)
            button(d,b,92,686,248,70,ink,paper,accent,button_color)
            hero(d,im,(636,160,731,637),s,medium)
        else:
            mast(78,61,455,31)
            draw_label(d,b["overline"],1357,70,634,20,quiet,align="right",slot="overline")
            if medium=="press":
                d.line([(80,132),(1360,132)],ink,3)
                d.line([(80,140),(1360,140)],ink,1)
            hero(d,im,(612,172,744,632),s,medium)
            titles(75,233,533,103,129)
            paragraph(d,b["description"],82,533,447,23,quiet)
            if timer:dial(82,665,164,43)
            button(d,b,83,723 if timer else 685,224,60,ink,paper,accent,button_color,True)
    elif kind=="app":
        mast(24,48,166,22)
        draw_label(d,b['overline'],366,54,140,12,quiet,align="right",slot="overline")
        if family=="utility":
            d.line([(24,94),(366,94)],rule,1)
            if timer:
                dial(195,138,336,94,'center')
                ticks(d,80,224,230,accent,10)
                hero(d,im,(35,255,320,266),s,medium)
                draw_label(d,b['title1'],28,555,153,27,ink,'title',slot='title1')
                draw_label(d,b['title2'],203,555,159,27,emphasis,'title',slot='title2')
            else:
                titles(25,116,340,38,48)
                hero(d,im,(25,224,340,348),s,medium)
            paragraph(d,b['description'],29,619,324,16,quiet)
        elif family=="cover":
            hero(d,im,(6,87,378,366),s,medium)
            titles(26,478,337,40,54)
            paragraph(d,b["description"],28,611,330,16,quiet)
            if timer:dial(27,686,330,27)
        else:
            titles(23,128,347,47,59)
            hero(d,im,(15,248,360,337),s,medium)
            paragraph(d,b["description"],27,609,333,16,quiet)
            if timer:dial(27,687,314,25)
        button(d,b,25,731,340,59,ink,paper,accent,button_color,family=='cover')
    else:
        mast(68,66,420,42)
        draw_label(d,b["overline"],1010,75,427,26,quiet,align="right",slot="overline")
        d.line([(70,150),(1010,150)],ink,2)
        if family=="cover":
            hero(d,im,(55,182,970,759),s,medium)
            titles(75,970,836,84,96)
        elif family=='utility' and timer:
            dial(66,204,950,188)
            ticks(d,79,393,591,accent,17)
            hero(d,im,(82,459,910,591),s,medium)
            draw_label(d,b["title1"],76,1080,440,69,ink,'title',slot='title1')
            draw_label(d,b["title2"],545,1080,456,69,emphasis,'title',slot='title2')
        else:
            titles(68,201,948,105,122)
            hero(d,im,(56,457,969,717),s,medium)
        d.line([(70,1200),(1010,1200)],rule,2)
        paragraph(d,b['description'],76,1247,567,26,quiet,3)
        button(d,b,697,1249,308,79,ink,paper,accent,button_color,True)
    return d


def interactive(b,photo):
    """Use the approved vector composition itself as the page so the export matches the contact sheet."""
    import re
    from toolkit.board import render
    modes=[]
    for layout_id in ("web","app"):
        draft=render(b,layout_id,1,photo)
        graphic=draft.svg_bytes().decode('utf8')
        graphic=re.sub(r'href="data:image/png;base64,[A-Za-z0-9+/=]+"','href="../media/subject.png"',graphic)
        graphic=graphic.replace('id="artwork"',f'id="artwork-{layout_id}"')
        # Keep text as vectors for the artwork and expose one accessible reading order outside the SVG.
        graphic=graphic.replace('<svg ','<svg aria-hidden="true" focusable="false" ',1)
        element=""
        if draft.cta:
            x,y,w,h=draft.cta
            coords=f"left:{100*x/draft.w:.6f}%;top:{100*y/draft.h:.6f}%;width:{100*w/draft.w:.6f}%;height:{100*h/draft.h:.6f}%"
            label=html.escape(b['button'],quote=True)
            element=f'<button class="hit" aria-label="{label}" style="{coords}"></button>'
        modes.append(f'<section class="{layout_id}">{graphic}{element}</section>')
    action=b["action"]
    backdrop,_,_,_,_=tokens(b)
    img="../poster/preview.png" if action=="poster" else "../media/subject.png"
    title=html.escape(b["brand"]+" · "+b["title1"]+b["title2"],quote=True)
    script="""<script>
const targets=[...document.querySelectorAll('.hit')],active='ACTION',initial=MINUTES*60;
let seconds=initial,ending=0,running=false,interval;
const preview=document.querySelector('dialog'),reader=document.querySelector('#readTime'),reset=document.querySelector('#reset'),notice=document.querySelector('output');
function setTimer(){
 const t=String(Math.floor(seconds/60)).padStart(2,'0')+':'+String(seconds%60).padStart(2,'0');
 document.querySelectorAll('[data-field=timer]').forEach(n=>n.textContent=t);
 if(reader)reader.textContent=t;
 const label=running?'暂停计时':seconds===0?'再来一次':seconds===initial?'开始计时':'继续计时';
 document.querySelectorAll('[data-field=button]').forEach(n=>n.textContent=label);
 targets.forEach(n=>n.setAttribute('aria-label',label));
 reset.hidden=seconds===initial&&!running;
}
function step(){
 seconds=Math.max(0,Math.ceil((ending-Date.now())/1000));
 if(!seconds){running=false;clearInterval(interval);notice.textContent='时间到了';}
 setTimer()
}
function activate(){
 if(active!=='timer'){preview.showModal();return}
 clearInterval(interval);notice.textContent='';
 if(running){step();running=false}else{if(seconds===0)seconds=initial;ending=Date.now()+1000*seconds;running=true;interval=setInterval(step,250)}
 setTimer()
}
targets.forEach(t=>t.addEventListener('click',activate));
reset.onclick=()=>{running=false;seconds=initial;notice.textContent='';clearInterval(interval);setTimer()};
document.querySelector('#close').onclick=()=>preview.close()
</script>"""
    script=script.replace("ACTION",action).replace("MINUTES",str(b["minutes"]))
    style="""*{box-sizing:border-box}body{margin:0;color:var(--ink);background:var(--paper);font-family:system-ui,sans-serif}
main{max-width:1680px;margin:auto;min-height:100vh;display:grid;align-content:center}
section{position:relative}svg{width:100%;height:auto;display:block}
.sheet{position:relative;width:100%}.app{display:none}.hit{position:absolute;cursor:pointer;background:transparent;border:0;min-height:44px}
.sr{position:absolute;height:1px;width:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.hit:hover,.hit:focus-visible{outline:2px solid var(--ink);outline-offset:3px}
dialog{max-width:min(88vw,1000px);max-height:90vh;border:0;background:var(--paper);box-shadow:0 20px 70px #0004}
dialog::backdrop{background:#12131a9e}dialog img{display:block;max-width:100%;max-height:75vh;margin:auto}
#close,#reset{font:inherit;color:var(--paper);background:var(--ink);border:0;cursor:pointer;padding:9px 16px}
.controls{position:absolute;right:6.4%;top:93%;display:flex;align-items:center;gap:15px}#close{float:right}
@media(max-width:740px){main{display:block;max-width:510px}.app{display:block}.web{display:none}.controls{top:94.3%;font-size:13px}#reset{padding:6px 15px}}"""
    accessible='<div class="sr"><h1>'+title+'</h1><p>'+html.escape(b['overline']+'。'+b['description'])+'</p>'
    if action=='timer':accessible+=f'<span id="readTime" role="timer" aria-label="剩余时间">{b["minutes"]:02d}:00</span>'
    accessible+='</div>'
    return ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><link rel="icon" href="icon-32.png"><link rel="stylesheet" href="tokens.css"><style>{style}</style></head>'
            f'<body><main>{accessible}<div class="sheet">{"".join(modes)}<div class="controls"><output role="status"></output><button id="reset" hidden>重置</button></div></div></main>'
            f'<dialog aria-label="{title}"><button id="close">关闭</button><img src="{img}" alt="{title}"></dialog>{script}</body></html>')
