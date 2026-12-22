"""Scoped ink repairs. All identities, hinges, animations and untouched textures stay local."""
from copy import deepcopy
from . import brief,drawing,layout
from studio import rig
from studio.rig import require
from studio.motion import obj

RULES="""Retouch ONLY the one vector group named in repair. Return its complete marks array, including unchanged marks.
Original artwork is upright 512 by 512, positive y down. Use absolute M L Q C Z paths. Never move its hinge,
placement, contact points, identifying silhouette or baseline. The whole group must stay near its old bounds.
If asked for a new interior mark, keep the original outline exactly. Respect the four ink roles, stroke widths
and physical construction. No typography, new background, glow, sparkles or unsupported elements.
Use the fewest marks that make the requested change legible at small size. Return only JSON. """


def linked(p):
    return p.get("artTag")==brief.digest({"bones":p["bones"],"parts":p["parts"]})


def repair_schema():
    return obj(marks=drawing.schema(False)["properties"]["layers"]["items"]["properties"]["marks"])


def rectangle(layer):
    points=[point for m in layer["marks"] for curve,_ in drawing.contours(m["path"]) for point in curve]
    xs,ys=zip(*points)
    return [round(min(xs),2),round(min(ys),2),round(max(xs),2),round(max(ys),2)]


def detail(p,layer_id,d):
    require(p and p.get('drawing') and p.get("brief"),"先打开一份有矢量分件的角色或画板")
    require("art" not in d['locks'] and "art" not in p['brief']['locks'],"主视觉已锁定。先解锁后再局部修改。")
    require(all(p["brief"][k]==d[k] for k in ("colors","medium","active")),
            "请先应用相同角色、媒介和色板。局部返修只改所选部件。")
    if p["format"]==rig.FORMAT:
        require(linked(p),"绑定或贴图已有手修，不能从旧图层覆盖。请保留现稿并从分件源稿另存。")
    layer=next((v for v in p["drawing"]["layers"] if v["id"]==layer_id),None)
    require(layer,"请选择一个存在的矢量图层")
    return dict(label=layer['label'],box=rectangle(layer),pivot=[layer['x'],layer['y']],marks=deepcopy(layer['marks']))


def apply_marks(doc,layer_id,reply):
    from toolkit.library import validated
    d=doc['brief']
    ref=detail(doc,layer_id,d)
    out=deepcopy(doc)
    actor=out['format']==rig.FORMAT
    data=out["drawing"]
    layer=next(v for v in data["layers"] if v["id"]==layer_id)
    layer["marks"]=reply["marks"]
    out["drawing"]=drawing.sanitize(data,"keys" in data)
    revised=next(v for v in out['drawing']['layers'] if v["id"]==layer_id)
    require(brief.digest(revised["marks"])!=brief.digest(ref["marks"]),"未检测到笔画变化，原稿保持不变")
    old=ref["box"]
    new=rectangle(revised)
    margin=max(4,min(18,.12*max(old[2]-old[0],old[3]-old[1])))
    require(all(abs(a-b)<=margin for a,b in zip(old,new)),"新笔画越过原分件范围，请缩小改动或另画造型")
    if actor:
        # Rebuild one image only. Place the new crop relative to the original hinge, independent of animation.
        size=576 if d["medium"]=="pixel" else 1024
        f=512/size
        image,_=drawing.draw_piece(revised,d,size)
        left,top,right,bottom=image.getbbox()
        target=next((r for r in out["parts"] if r["id"]==layer_id),None)
        require(target and target["bone"]==layer_id,"绑定和分件不匹配")
        target.update(image=rig.b64(image.crop((left,top,right,bottom))),x=(left+right)*f/2-layer["x"],
                      y=layer["y"]-(top+bottom)*f/2,w=(right-left)*f,h=(bottom-top)*f)
        require(target['image']!=next(r['image'] for r in doc['parts'] if r['id']==layer_id),"像素没有变化，原稿保持不变")
        out["artTag"]=brief.digest({"bones":out['bones'],"parts":out['parts']})
    else:
        drawing.draw_piece(revised,d,768)
    newdoc=validated(out)
    for key in set(doc)-{'drawing','parts','artTag'}:
        require(doc[key]==newdoc.get(key),"局部编辑意外改变其他数据")
    if actor:
        require(all(a==b for a,b in zip(doc["parts"],newdoc["parts"]) if a["id"]!=layer_id),"其他贴图发生改变")
    return newdoc


def contrast_ink(color,ground,other):
    """Move an ink only far enough towards the paper to clear the selected ground."""
    if layout.contrast(color,ground)>=2.85:return color
    rgb=lambda value:[int(value[i:i+2],16) for i in (1,3,5)]
    a,b=rgb(color),rgb(other)
    for n in range(1,101):
        out="#%02X%02X%02X"%tuple(round(x+(y-x)*n/100) for x,y in zip(a,b))
        if layout.contrast(out,ground)>=2.85:return out
    return color


def adapt(p,ground):
    """Create an independent matte-specific print. Never change the baseline, paper or animation."""
    from . import production,quality
    require(p.get("drawing") and p["format"]==rig.FORMAT and linked(p),"需要尚未手改绑定的矢量角色")
    require(ground in ("light","dark"),"请选择深色底或浅色底")
    matte={"dark":"#17222D","light":"#FAF7F0"}[ground]
    d=deepcopy(p['brief'])
    require(not set(d["locks"])&{"art","palette"},"主图或色板已锁定，请先解除对应锁定")
    colors=d["colors"]
    opposite=max([*colors,"#FFFFF8","#0B141A"],key=lambda v:layout.contrast(v,matte))
    # Keep paper and ink separated. Only the primary boundary ink changes in this proof.
    k=1 if layout.contrast(colors[1],matte)<layout.contrast(colors[0],matte) else 0
    new_ink=contrast_ink(colors[k],matte,opposite)
    require(new_ink!=colors[k],"主墨与所选底色已能区分，建议手工调整具体部件")
    colors[k]=new_ink
    require(layout.contrast(*colors[:2])>=4.5,"调色后纸墨区分不足，请在色板里手调并复查")
    out=production.project_settings(p,d)
    out['name']=out['name'][:39]+("Night" if ground=="dark" else "Day")
    out['title']=out['title'][:34]+(" · 深底" if ground=="dark" else " · 浅底")
    require(out["bones"]==p["bones"] and out["clips"]==p["clips"],"底色适配不能改变动作")
    out["proofGround"]=ground
    before=quality.audit(p,False)['stats'].get(ground+"LowEdge")
    after=quality.audit(out,False)['stats'].get(ground+"LowEdge")
    require(before is not None and after is not None and after<before,"没有测到轮廓改善，原稿保持不变。请手动调整。")
    production.append_log(out,"director","ground",ground)
    return out,dict(ground=matte,before=before,after=after,original=p['brief']['colors'][k],ink=new_ink)

def proofs(doc,updated,layer_id):
    from studio.rig import b64
    from PIL import Image
    layers=[next(v for v in p["drawing"]["layers"] if v["id"]==layer_id) for p in (doc,updated)]
    images=[drawing.draw_piece(layer,doc['brief'],1024)[0] for layer in layers]
    corners=[im.getbbox() for im in images]
    cropped=(min(k[0] for k in corners)-10,min(k[1] for k in corners)-10,
             max(k[2] for k in corners)+10,max(k[3] for k in corners)+10)
    def clip(im):
        inside=im.crop(cropped)
        inside.thumbnail((400,190),Image.Resampling.LANCZOS)
        return b64(inside)
    return dict(images=[clip(im) for im in images],label=layers[0]['label'],
                kept=len(doc['drawing']['layers'])-1,counts=[len(v['marks']) for v in layers])


def recorded(doc):
    import json
    from . import production
    demo=json.loads((rig.ROOT/'directions/seal.json').read_text(encoding='utf-8'))
    layer=next((v for v in doc.get('drawing',{}).get('layers',[]) if v['id']=='letter'),None)
    require(layer and demo['check']==brief.digest(layer),"此演示仅用于未修改过信封的阿渡样例")
    role='character' if doc['format']==rig.FORMAT else 'illustrator'
    req=dict(doc=doc,direction=doc["brief"],role=role,scope="repair",layerId="letter",prompt=demo['prompt'])
    return production.run_task(req,False,lambda *_:(dict(marks=demo['marks']),dict(demo['info'],recorded=True)))
