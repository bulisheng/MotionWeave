"""Measurable production checks plus explicit human decisions. No synthetic aesthetic score."""
from datetime import datetime,timezone
from copy import deepcopy
from hashlib import sha256
import json
import io
import re
from PIL import Image, ImageDraw, ImageFont
import numpy as np
from studio import rig
from studio.rig import require,word,number,b64,decode_image
from . import brief,layout

HUMAN={
    "identity":"缩小后能辨认主体，设定中的标志物没有变形或消失",
    "construction":"按 100% 核过关节、接触点、道具结构与文字，未发现穿帮",
    "intent":"对照用途核过按钮、动线或动作节奏，画面没有多余装饰",
    "rights":"确认素材使用权与拟交付的设备、尺寸、格式"
}


def render_hash(p):
    return brief.digest({k:v for k,v in p.items() if k not in {"signoff","worklog"}})


def style_proof(img):
    """A local reference yields only four swatches and a digest. No path or bytes become project metadata."""
    im=img.convert("RGBA")
    im.thumbnail((240,240))
    rgba=np.asarray(im)
    pixels=rgba[rgba[:,:,3]>128][:,:3]
    require(len(pixels)>15,"参考图可见像素不足")
    palette=Image.fromarray(pixels.reshape(-1,1,3)).quantize(colors=12,method=Image.Quantize.MEDIANCUT)
    pl=palette.getpalette()
    colors=['#%02X%02X%02X'%tuple(pl[k*3:k*3+3]) for _,k in sorted(palette.getcolors(),reverse=True)]
    colors=list(dict.fromkeys(colors))
    require(len(colors)>=4,"参考图不足四种可区分颜色，请换图或手选色位")
    light=max(colors,key=layout.luminance)
    dark=min(colors,key=layout.luminance)
    if layout.luminance(colors[0])<.25:paper,ink=dark,light
    else:paper,ink=light,dark
    rest=[c for c in colors if c not in (paper,ink)]
    def saturation(c):
        parts=[int(c[i:i+2],16) for i in (1,3,5)]
        return max(parts)-min(parts)
    accent=max(rest,key=lambda v:saturation(v)*min(layout.contrast(paper,v),4.5))
    spot=max([s for s in rest if s!=accent],key=lambda v:sum(abs(int(v[i:i+2],16)-int(accent[i:i+2],16)) for i in (1,3,5)))
    return dict(digest=sha256(rig.encode_png(img)).hexdigest(),colors=brief.palette([paper,ink,accent,spot]))


def signatures(p):
    from toolkit.library import KINDS
    kind=KINDS[p['format']]
    def group(keys):
        return brief.digest({k:p[k] for k in keys if k in p})
    values={}
    if kind=="board":
        values["art"]=group(("image","illustration","drawing","subject") if not any(p.get(k) for k in ("image","illustration","drawing")) else ("image","illustration","drawing","iconLayers"))
        values["words"]=group(("brand","overline","title1","title2","description","button"))
        values["composition"]=group(("composition","layout","scale","action","minutes"))
    elif kind=="map":
        values["terrain"]=group(("tiles","spawn","exit"))
        values["art"]=group(("textures","objects","seed","theme","layers"))
    elif kind=="character":
        values["art"]=group(("parts","bones"))
    elif kind=="surface":
        values["art"]=group(("texture","setup"))
    d=p.get("brief",{})
    if d:
        values["palette"]=brief.digest(d["colors"])
        values["cast"]=brief.digest((d["active"],d["cast"]))
        if (p.get("drawing") or kind=="map") and "art" in values:
            values["art"]=brief.digest([values["art"],d['colors'],d['medium']])
    return values


def enforce(previous,new):
    if previous["format"]==brief.FORMAT:
        brief.save_changes(previous,new)
        return
    require(previous["format"]==new["format"],"不能用不同种类的工程覆盖，请另存")
    fields=set(previous.get("brief",{}).get("locks",[]))
    if not fields:return
    require('brief' in new,"带锁定项的工程需要保留设定")
    fields.intersection_update(new["brief"]["locks"])
    old=signatures(previous);after=signatures(new)
    for k in fields:
        if k in old:require(old[k]==after.get(k),brief.LOCKS[k]+"已锁定。请先主动解锁，或另存为新方案。")


def mini(im,size,bg=None,silhouette=False,border=0):
    im=im.convert('RGBA').copy()
    if not im.getbbox():return Image.new("RGBA",(size,size),bg)
    im=im.crop(im.getbbox())
    im.thumbnail((size-2*border,size-2*border),Image.Resampling.LANCZOS)
    if silhouette:
        a=im.getchannel("A").point(lambda n:255 if n>=84 else 0)
        im=Image.new("RGBA",im.size,"#1B2530");im.putalpha(a)
    out=Image.new("RGBA",(size,size),bg)
    out.alpha_composite(im,((size-im.width)//2,(size-im.height)//2))
    return out


def view_source(p):
    from toolkit import board,paint,service,mesh
    from toolkit.library import KINDS
    k=KINDS[p["format"]]
    if k=="character":return service.actor_image(p,None,0,960)
    if k=="map":return paint.compose(p,only={"land","props"})
    if k=="surface":
        c=p["clip"]
        return mesh.as_image(mesh.render(c,mesh.sample(c,.36),mesh.rig_texture(decode_image(p['texture']),p['pma']),
                                         mesh.viewport([c],800,800)))
    if k=="board":return board.picture(p)
    raise rig.InputError("先打开要检查的作品")


def signature_state(p):
    signed=p.get("signoff") or {}
    if not signed:return 'draft'
    if signed.get("state")=="approved" and (set(signed.get("checked",[]))!=set(HUMAN) or not signed.get("at")):return "draft"
    if signed.get("hash")!=render_hash(p):return 'changed'
    return signed.get("state","draft")


def preserve(src,clean):
    s=src.get("signoff")
    if s:
        require(isinstance(s,dict) and type(s.get("checked",[])) is list and all(k in HUMAN for k in s.get("checked",[])),"审稿勾选项无效")
        require(s.get('state')!='approved' or set(s.get('checked',[]))==set(HUMAN),"确认记录缺少人工勾选项")
        require(isinstance(s,dict) and s.get("state") in ("approved","revise") and re.fullmatch(r'[a-f0-9]{64}',s["hash"]),"审稿记录无效")
        clean["signoff"]=dict(state=s['state'],hash=s["hash"],note=brief.line(s.get('note',''),280),
                              at=word(s['at'],45),checked=[k for k in HUMAN if k in s.get('checked',[])])
    if "worklog" in src:
        events=rig.items(src["worklog"],24,0)
        clean["worklog"]=[dict(role=word(v["role"],20),scope=word(v["scope"],30),note=brief.line(v.get("note",""),280)) for v in events]
    return clean


def audit(p,images=True,clip_name=None):
    from toolkit import board,scene,service,mesh
    from toolkit.library import KINDS
    kind=KINDS[p["format"]]
    d=p.get("brief")
    rows=[]
    stats={}
    poses=[]
    selected=None
    def add(code,severity,title,why,fix=""):
        rows.append(dict(code=code,severity=severity,title=title,detail=why,fix=fix))
    if not d:add("brief","note","缺少项目设定","旧工程可以照常使用，但不能核对角色与主色。","在开工台选一份设定再应用到这个作品。")
    if d:
        if not d["subject"] or not d["use"] or not d["audience"]:add("purpose","warn","创作要求不完整","主体、产品用途或目标用户留空。","先用一句话写出谁在何处做哪件事。")
        if d["reference"] and d["colors"]!=d["reference"]["colors"]:
            add("swatch","note","色板已手调","当前色位与最初从参考图提取的色位有差别。","确认这是有意的色彩取舍。")
        if layout.contrast(*d['colors'][:2])<4.5:add("insufficient","error","纸墨对比不足","纸色和墨色的对比度低于 4.5∶1。","拉开纸色与墨色的明度。")
        else:add("ink","pass","纸墨有足够对比",f"明暗对比度 {layout.contrast(*d['colors'][:2]):.2f}∶1，仅检查色值。")
        stats["inks"]=d["colors"]
        if kind=="character":
            role=brief.cast(d)
            if p.get('boundMember',d['active'])!=d['active']:
                add("wrong-cast","error","档案与原稿不匹配","当前档案所选的角色与原有绑定不同。","回到美术指导切换档案，或从角色原稿库打开对应角色。")
            if not all(role.get(k) for k in ("identity","outline","signature","acting")):
                add("cast","warn","角色档案有缺口","身份、剪影、识别物和动作习惯需要分别写清。")
            if p.get("drawing") and p.get("artTag")!=brief.digest({"parts":p["parts"],"bones":p["bones"]}):
                add("ref","warn","原始绑定或贴图已变化","当前角色与首次生成的分件不同。","核过差异再签审。修改后的动作以实际骨骼工程为准。")
        if len(set(c["outline"].strip() for c in d['cast'] if c["outline"]))<len([c for c in d['cast'] if c["outline"]]):
            add("twins","warn","有角色共用同一剪影说明","仅换颜色可能无法区分角色。","用体态、比例或道具朝向区分。")
    if kind=="board":
        if p.get('placeholder'):add('blank','error','主图还没有确定','当前只显示工作占位图形。','使用视觉插画岗位或选择自己的主图。')
        paper,ink,accent,_,label=layout.tokens(p) if d else board.PALETTE[p['palette']]
        action=p.get('action','poster')
        stats['cta']=round(layout.contrast(accent,label),2)
        if action!="none" and stats["cta"]<4.5:add("cta","error","按钮对比不足","前景与底色不足 4.5∶1。","调整强调色。")
        text=" ".join(p[k] for k in ('overline','title1','title2','description','button'))
        vague=[phrase for phrase in ("开启全新","赋能","轻松拿捏","一键解锁","尽享","极致体验","焕新","探索无限可能","沉浸式","邂逅美好") if phrase in text]
        if vague:add("copy","warn","文案偏泛","检测到「"+"、".join(vague)+"」。","换成真实场景、行为或对象。")
        cta=p["button"]
        if (action!="none" and (re.search("注册|登录|立即购买|订阅|下载|加入会员|去支付",cta)
            or ("计时" in cta and action!="timer") or ("海报" in cta and action!="poster")
            or (action=="timer" and not re.search("计时|专注|开始|分钟|倒数",cta)))):
            add("destination","error","按钮与点击结果不一致",f"按钮写着「{cta}」，实际行为为「{layout.ACTIONS[action]}」。","修改按钮文字或选择正确的网页动作。")
        if not d:add("layout","warn","旧版固定装饰","旧构图可能重复使用圆形底板、四角星、色点和重复眉题。","应用适合用途的新版构图。")
        else:
            source=board.picture(p)
            for target in ('web','app','poster','icon'):
                page=board.render(p,target,1,source)
                if any(x<0 or x+w>page.w+1 or y<0 or y+h>page.h+1 for _,x,y,w,h in page.labels):
                    add("trim-"+target,"error",target+" 文字越界","文字框超出画板。","精简标题或调换构图。")
                if target=="app" and any(size<12 for _,_,_,_,size in page.labels):
                    add("tiny","warn","手机上有小字","至少一处字号低于 12 px。","缩短该行并看手机真机。")
                if not page.hero:continue
                l,t,w,h=page.hero
                if min(l,t)<0 or l+w>page.w or t+h>page.h:
                    add("crop-"+target,"warn",target+" 主图有裁切","成品会裁掉部分主体。","降低主图缩放或确认有意出血。")
                overlap=any(min(l+w,x+tw)-max(l,x)>4 and min(t+h,y+th)-max(t,y)>4 for _,x,y,tw,th in page.labels)
                if overlap:add("overlap-"+target,"warn",target+" 主图与文字框相交","可能是透明留白，也可能遮挡文字。","按实际画幅检查叠压处。")
    if kind=="map":
        info=scene.audit(p)
        stats['route']=len(info['path'])
        for issue in info["issues"]:add("navigation","error","场景通行",issue,"回到地图修改起终点或移开阻挡物。")
        if not info["issues"]:add("route","pass","场景可通行",f"推荐路径通过 {len(info['path'])} 格。")
        from collections import Counter
        pile=Counter((o["i"],o["j"]) for o in p["objects"])
        if any(v>2 for v in pile.values()):add("stack","warn","同格物件较多","至少三个物件放在同一格，可能堆叠穿帮。")
    if kind in ("character","surface"):
        errors=[]
        if kind=="character":
            selected=clip_name or p["clips"][0]["name"]
            require(selected in [c["name"] for c in p["clips"]],"所选片段不存在")
            stats['selectedClip']=selected
            stats['clips']=len(p['clips'])
            for clip in p["clips"]:
                if not clip["loop"]:continue
                a=rig.pose(p,clip,0);b=rig.pose(p,clip,clip["duration"])
                if any(max(abs(x-y) for x,y in zip(a[k],b[k]))>.02 for k in a):errors.append(clip["name"])
        elif p["loop"]:
            a,b=p["clip"]["frames"][0],p["clip"]["frames"][-1]
            if mesh.shape(a)!=mesh.shape(b) or any(max(abs(x-y) for x,y in zip(i["vertices"],j["vertices"]))>.5 for i,j in zip(a["visible"],b["visible"])):
                errors.append(p["name"])
        if errors:add("loop","warn","循环首尾不齐","、".join(errors),"修改首尾帧或使用单次播放。")
        else:add("loop","pass","循环端点未发现跳变","仍需检查重心、触地和附件穿插。")
        if images:
            for ratio in (0,.22,.45,.72,1.):
                poses.append(b64(service.preview(p,position=ratio,clip=selected).resize((160,160),Image.Resampling.LANCZOS)))
    pic=view_source(p)
    if kind!="map":
        import numpy as np_local
        from PIL import ImageFilter
        tile=mini(pic,168,border=4)
        mask=tile.getchannel("A").point(lambda n:255 if n>180 else 0)
        ring=(np_local.asarray(mask)>128)&(np_local.asarray(mask.filter(ImageFilter.MinFilter(3)))<128)
        if ring.any():
            rgb=np_local.asarray(tile)[:,:,:3][ring]/255.
            lin=np_local.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
            light=lin@np_local.array([.2126,.7152,.0722])
            for tag,c in (("dark","#17222D"),("light","#FAF7F0")):
                bg=layout.luminance(c)
                diff=(np_local.maximum(light,bg)+.05)/(np_local.minimum(light,bg)+.05)
                low=float(np_local.mean(diff<1.7))
                stats[tag+"LowEdge"]=round(low,4)
                if low>.45:
                    label="深色" if tag=="dark" else "浅色"
                    add("edge-"+tag,"note",label+"背景下部分边缘接近底色",f"样图边缘约 {low:.0%} 的取样点对比低于 1.7∶1。","对照实际底色，按需要换背景或手调轮廓。")
    tiny=mini(pic,48,border=2)
    a=np.asarray(tiny.getchannel('A'))>120
    stats.update(opaque48=int(a.sum()),occupied=round(float(a.mean()),4),dimensions=list(pic.size))
    if a.sum()==0:add("empty","error","缩略图为空","48 像素下没有可见主体。")
    elif a.mean()<.075:add("thin","warn","缩略图主体过细","48 像素下主体实色面积不到 7.5%。","收紧构图，优先保留标志性轮廓。")
    else:add("thumb","pass","缩略图保留了可见主体",f"48×48 中有 {a.sum()} 个主体像素。是否容易辨认需人工确认。")
    if p.get('drawing'):
        strokes=[shape['width'] for l in p['drawing']['layers'] for shape in l['marks'] if shape['stroke']!='none']
        stats["fineStrokes"]=sum(v*48/512<.65 for v in strokes)
        if kind=='board' and p.get('iconLayers'):
            stats['iconLayers']=len(p['iconLayers'])
            add('separateIcon','pass','已使用独立图标构图',f"仅使用 {len(p['iconLayers'])} 个图层，页面主图保持完整。")
        if stats["fineStrokes"]>=5:add('fine','note','小尺寸会丢失细线',f"{stats['fineStrokes']} 条原始线宽折算后低于 0.65 px。","优先看小图中的眼睛、工具和边界。")
    hard=sum(row["severity"]=="error" for row in rows)
    soft=sum(row["severity"]=="warn" for row in rows)
    out=dict(hash=render_hash(p),status=signature_state(p),rows=rows,checks=HUMAN,stats=stats,errors=hard,warnings=soft,notes=sum(row["severity"]=="note" for row in rows))
    if kind in ('map','character','surface'):
        out["checks"]=dict(HUMAN)
        out["checks"]["intent"]=("关闭路线提示后仍能区分入口、可走区域与终点，前景没有长期挡住角色" if kind=='map'
                                 else "不看文字也能读出动作方向，预备、发力与收势符合玩法")
        out["checks"]["construction"]=("检查地形落差、碰撞、装饰与路径是否一致" if kind=='map'
                                        else "已按原尺寸检查关节、接触点和道具，未发现穿帮")
    if images:
        out["previews"]=dict(dark=b64(mini(pic,270,"#17222D",border=10)),light=b64(mini(pic,270,"#FAF7F0",border=10)),
                             mask=b64(mini(pic,128,"#F2EAD9",True,7)),small=b64(tiny),poses=poses)
        if kind=="board":
            out["previews"]["icon48"]=b64(board.render(p,'icon').im.resize((48,48),Image.Resampling.LANCZOS))
    return out


def sign(doc,state,checked,note,signature):
    require(state in ("revise","approved"),"该操作只能退修或确认")
    require(isinstance(checked,list) and all(v in HUMAN for v in checked),"核对项无效")
    require(signature==render_hash(doc),"作品已更新，请重新审稿")
    if state=="approved":
        require(set(checked)==set(HUMAN),"请逐项核对后再确认")
        require(not audit(doc,False)["errors"],"仍有明确错误，请修复后再确认")
    else:require(note.strip(),"请写下退修依据")
    doc=dict(doc)
    doc['signoff']=dict(hash=signature,state=state,at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        checked=checked,note=brief.line(note,280))
    return doc
