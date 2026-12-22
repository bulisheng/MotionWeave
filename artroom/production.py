"""Single dispatch path for the desktop, command line and local MCP server."""
from copy import deepcopy
from functools import lru_cache
import html
import json
import re
from pathlib import Path
from PIL import Image
from studio import rig,models,motion
from studio.rig import require,word,identifier
from toolkit import board,scene,paint,mesh
from toolkit.library import KINDS,validated
from . import brief,drawing,quality,layout,seeds,finishing

PRESETS=("post","keeper","focus","valley")
COPY={"headline":("title1","title2"),"description":("description",),"button":("button",),
      "board":("overline","title1","title2","description","button"),"layout":("composition",)}
CORRECTIONS={
    "less":"去掉泛用装饰，减少无功能细节。通过轮廓和真实结构表现，不用额外亮点。",
    "identity":"保持角色的标志物、轮廓和固定服装，只处理姿态或构图。",
    "plain":"直接写用户能做的事情，不用情绪口号或没有依据的承诺。",
    "rhythm":"预备动作更清楚，发力后给末端一个较短的收势和停顿。"
}


def append_log(doc,role,scope,note=""):
    doc['worklog']=[*doc.get("worklog",[]),dict(role=role,scope=scope,note=brief.line(note,280))][-24:]


def project_settings(doc,d):
    out=deepcopy(doc)
    old=doc.get('brief')
    clean=brief.save_changes(old,d) if old else brief.validate(d)
    kind=KINDS[doc["format"]]
    require(kind!="direction","请选择具体的作品")
    if kind=="board":
        if not old:
            out.update(composition="utility" if clean['product']=='app' else 'folio',action="subject",minutes=25)
        if out.get("drawing") and "art" in clean["locks"] and old:
            require(old['colors']==clean["colors"] and old['medium']==clean['medium'],"主图已锁定。改色前请先明确解锁。")
    if kind=="character" and old and doc.get("drawing") and (old["medium"],old["colors"])!=(clean["medium"],clean["colors"]):
        require("art" not in clean["locks"],"主图锁定中，不能重绘分件")
        require(doc.get("artTag")==brief.digest({"bones":doc["bones"],"parts":doc["parts"]}),
                "绑定或贴图已手修。为保留编辑，请另存原稿后从源图重新分色。")
        art,_=drawing.character(doc['drawing'],clean,"art direction","re-ink")
        out['parts']=art['parts']
        out['artTag']=brief.digest({"bones":out["bones"],"parts":out["parts"]})
    if kind=="character" and old:
        owner=doc.get("boundMember",old["active"])
        if owner!=clean["active"]:out["boundMember"]=owner
        else:out.pop("boundMember",None)
    out.update(brief=clean)
    append_log(out,"director","apply")
    new=validated(out)
    if old:quality.enforce(doc,new)
    return new


def carry(b,source):
    """Make reuse explicit instead of carrying the previous board's title or status across projects."""
    d=deepcopy(source["brief"])
    d["locks"]=[k for k in d["locks"] if k in ("cast","palette")]
    char=source['format']==rig.FORMAT
    b.update(brief=d,composition="folio" if char else "cover",action="subject",brand=d["title"][:18],
             overline="角色图鉴" if char else "场景一览",title1=source["title"][:13],title2="角色原画" if char else "场景地图",
             description=(d["subject"] or d['use'] or source["title"])[:90],button="查看原画" if char else "放大地图",
             origin=quality.render_hash(source))
    return b


def plan_task(data):
    d=data["direction"]
    role=data["role"];scope=data['scope']
    plan=brief.workflow(d,role,scope,data['prompt'],data.get('revisionNote',''))
    prev=data.get("doc")
    if prev:
        if scope in ('keys','motion','repair'):
            from .actors import compatible
            compatible(prev,d)
        if prev.get("brief"):
            require(set(prev["brief"]["locks"])<=set(d["locks"]),"岗位任务不能解除已有锁定。请先在原稿设定中解除对应锁定。")
            brief.save_changes(prev["brief"],d)
        if prev.get("signoff",{}).get("state")=="revise" and not data.get('revisionNote'):
            plan["instructions"]["revision"]=prev["signoff"]["note"]
        if scope in COPY:
            require(prev["format"]==board.FORMAT,"该岗位需要一份已有的画板")
            plan["instructions"]["current"]={k:prev[k] for k in ('brand','title1','title2','description','overline','button')}
            plan["instructions"]["buttonTarget"]=layout.ACTIONS[prev.get('action','subject')]
        if scope in ("motion","keys"):
            require(prev["format"]==rig.FORMAT,"请先打开角色工程")
    elif scope in ("motion","keys","surface"):require(False,"请先选择已有角色或网格工程")
    if prev and scope in COPY:
        before=prev.get('brief')
        if before:
            require((before['medium'],before['colors'])==(d['medium'],d['colors']),"请先应用媒介和色板。界面改稿不能暗中重画主图。")
    if scope=="repair":
        require(prev and ((role=="character" and prev["format"]==rig.FORMAT) or
                          (role=="illustrator" and prev["format"]==board.FORMAT)),
                "角色分件由角色原画岗位修订，画板图层由视觉插画岗位修订")
        plan["instructions"]["repair"]=finishing.detail(prev,data.get("layerId"),d)
    if scope=="map" and prev and {'art','terrain'}<=set(d['locks']):
        require(False,"地形和主图已锁定，未调用模型。")
    if scope=="board" and "words" in d["locks"]:require(False,"当前文案已锁定，请切换为只改构图")
    return plan


def create_text(working,plan,call):
    keys=COPY[plan["scope"]]
    text={k:{"type":"string"} for k in keys}
    if "composition" in text:text["composition"]=motion.enum(*layout.LAYOUTS)
    system=("Only return the fields in this field-level brief. Respect existing brand names, target and fixed copy."
            " Simplified Chinese. title1 and title2: 2-7 characters each, two natural halves of one title. "
            "description: 12-34 characters, one concrete action or benefit. overline: label under 10 characters. "
            "button: 2-6 characters matching its real action. A timer must say 开始计时. "
            "For layout use folio (editorial), cover (full scene), utility (functional task). ")
    reply,info=call(system,motion.obj(**text))
    working.update({k:reply[k] for k in keys})
    return working,info


def base_board(d):
    name=brief.cast(d)['name']
    return board.make(dict(title=d["title"],brand=d["title"][:18],overline=brief.PRODUCTS[d["product"]],
                           title1=name,title2="作品一览",description=(d["use"] or d["subject"] or d["title"])[:95],
                           button="查看原画",action="subject",brief=d,composition="folio"))


def run_task(data,cloud=False,override=None):
    from toolkit import service
    d=brief.validate(data["direction"])
    provider=data.get("provider","local")
    model=data.get("modelName") or None
    require(provider in ("codex","local"),"请选择本地或现有 Codex 订阅")
    require(provider!="codex" or cloud,"此入口未授权本次云端调用")
    old=validated(data['doc']) if data.get("doc") else None
    job=plan_task(dict(data,direction=d,doc=old))
    kind=data['scope']
    phrase=job['instructions']["direction"]
    revision=job['instructions'].get('revision','')
    def call(system,schema):
        if override is not None:return override(system,job,schema)
        return models.infer(provider,model,system+"\n"+brief.context(job),phrase,schema)
    if kind=="repair":
        raw,meta=call(finishing.RULES,finishing.repair_schema())
        fresh=finishing.apply_marks(old,data["layerId"],raw)
        meta.update(layerId=data["layerId"])
    elif kind=="actor":
        require(provider=="codex" or override,"分件原画使用 Codex 长结构输出。可用本机样例免调用开工。")
        raw,meta=call(drawing.DRAW+drawing.ACTOR,drawing.schema(True))
        fresh,w=drawing.character(raw,d,provider+" · "+meta["model"],phrase)
        meta["warnings"]=w
    elif kind=="visual":
        require(provider=="codex" or override,"高精度矢量图使用 Codex 长结构输出")
        require(not old or old["format"]==board.FORMAT,"请选择画板作为插画载体")
        fresh=deepcopy(old) if old else base_board(d)
        raw,meta=call(drawing.DRAW+drawing.PICTURE,drawing.schema(False))
        for k in ("iconLayers","image","illustration","origin","sourcePose","placeholder"):fresh.pop(k,None)
        fresh.update(drawing=drawing.sanitize(raw,False),brief=d,scale=1)
    elif kind in COPY:
        fresh=deepcopy(old) if old else base_board(d)
        fresh['brief']=d
        fresh,meta=create_text(fresh,job,call)
    elif kind=="map":
        require(not old or old["format"]==scene.FORMAT,"请输入地图工程")
        require(not (old and {'terrain','art'}<=set(d['locks'])), '地形和场景内容都已锁定')
        raw,meta=call(scene.DIRECT+" Keep a readable approach and use clustered landmarks. Avoid filling every available cell.",scene.map_schema())
        fresh=scene.make(service.preserve_intent(raw,phrase,False))
        fresh['brief']=d
        if old:
            # User images, custom layers and obstacles stay local and editable even after a text revision.
            fresh.update(textures=deepcopy(old['textures']),layers=deepcopy(old['layers']))
            if "terrain" in d["locks"]:
                for k in ("tiles","spawn","exit"):fresh[k]=deepcopy(old[k])
            if "art" in d["locks"]:
                for k in ("theme","objects","seed"):fresh[k]=deepcopy(old[k])
            else:
                users=[o for o in old['objects'] if o["kind"] in old['textures']]
                ids={o["id"] for o in users}
                fresh["objects"]=[o for o in fresh["objects"] if o["id"] not in ids and
                                  fresh["tiles"][o["i"]+o["j"]*scene.N]["kind"] not in ("void","path","bridge","stone")][:180-len(users)]+users
            if {"terrain","art"}<=set(d["locks"]):require(False,"地形与场景内容均锁定，请先解锁目标范围")
    elif kind in ("keys","motion"):
        name=rig.identifier(data.get("clipName") or "action"+str(len(old["clips"])+1))
        require(len(old["clips"])<48 and name.lower() not in {q["name"].lower() for q in old["clips"]},"片段同名或达到数量上限")
        direct=kind=="keys"
        from studio.director import authored,authored_prompt,authored_schema
        raw,meta=call(authored_prompt(old) if direct else motion.instructions(old["bones"]),
                      authored_schema(old["bones"]) if direct else motion.schema(old["bones"]))
        source=provider+" · "+meta["model"]
        clip,w=authored(old,raw,name,phrase,source) if direct else motion.compile_clip(old,raw,name,source,phrase)
        meta.update(warnings=w,clip=name)
        fresh=deepcopy(old);fresh["clips"].append(clip);fresh["brief"]=d
    elif kind=="surface":
        from toolkit.choreography import direct
        who=brief.cast(d)
        prompt=phrase+"。动作性格："+who["acting"]+"。避免："+who["avoid"]+"。返修："+revision
        fresh,meta=direct(old,prompt[:900],provider,model,data.get("loop",True),data.get("binding"))
        fresh["brief"]=d
    else:raise rig.InputError("未知任务")
    fresh=validated(fresh)
    if old and kind not in ("actor","surface"):
        quality.enforce(old,fresh)
        if kind in ("motion","keys"):
            require(old["parts"]==fresh["parts"] and old["bones"]==fresh["bones"] and
                    old["clips"]==fresh["clips"][:-1],"动作师不能更改原稿或旧轨道")
    append_log(fresh,data["role"],kind,revision or (data.get("layerId","") if kind=="repair" else ""))
    if old and kind in COPY:
        for field in set(old)-set(COPY[kind])-{'brief','worklog'}:
            require(old[field]==fresh.get(field),"发生未请求的字段变更")
    if kind=='repair':meta['proof']=finishing.proofs(old,fresh,data['layerId'])
    return dict(doc=fresh,info={**meta,"scope":kind,"role":data["role"],"removed":job["removed"]})


def candidate(doc,composition):
    require(doc.get("format")==board.FORMAT and doc.get("brief"),"仅支持带项目设定的画板")
    require(composition in layout.LAYOUTS,"未知构图")
    p=dict(doc,composition=composition)
    quality.enforce(doc,p)
    return validated(p)


def preview_set(doc,view="web"):
    require(view in board.SIZES,"画幅无效")
    require(doc["format"]==board.FORMAT and doc.get('brief'),"先选择新版画板")
    source=board.picture(doc)
    result=[]
    for key,name in layout.LAYOUTS.items():
        temp=dict(doc,composition=key)
        canvas=board.render(temp,view,1,source)
        image=canvas.im
        image.thumbnail((790,530))
        result.append(dict(key=key,name=name,image=rig.b64(image),rect=list(canvas.hero)))
    return result


def game_start(data):
    """A clean game working map with a brief. No previous board or example character is attached."""
    role=data["role"]
    require(role in ('scene','character'),"请选择游戏角色或场景")
    medium=data['medium']
    require(medium in brief.MEDIA,"请选择媒介")
    title=word(data["title"],30);subject=word(data["subject"],168)
    d=brief.template(title,"game",medium,brief.line(data.get('audience',''),96),
        "看清主角与道具，辨认动作意图" if role=='character' else "看清起点和任务目标，找到一条能走通的路",
        subject,brief.MEDIA[medium]['colors'],[brief.line(data.get("actorName",""),20) or title[:18],subject[:68],"","","",""])
    p=scene.blank()
    p.update(title=title,name="NewMap",brief=brief.validate(d))
    return validated(p)


def kickoff(title,product,subject,audience,medium,role,actor_name="",colors=None):
    """Produce a clean starting brief without copying any unrelated sample art or prompts."""
    from PIL import Image
    require(product in brief.PRODUCTS and medium in brief.MEDIA and role in brief.JOBS,"项目类别或岗位无效")
    title=word(title,30)
    d=brief.template(title,product,medium,brief.line(audience,96),"",word(subject,168),colors or brief.MEDIA[medium]['colors'],
                     [brief.line(actor_name,20) or title[:18],subject[:66],"","","",""])
    d=brief.validate(d)
    doc=base_board(d)
    doc.update(name="Untitled",title=title,brand=title[:18],title1=title[:18],
               title2=brief.PRODUCTS[product],description=subject[:90],action='none',
               composition='utility' if product=='app' else 'folio',placeholder=True)
    # Explicitly marked placeholder. No unrelated diorama is inserted into a new brief.
    paper,ink,accent,_=d["colors"]
    from PIL import ImageDraw
    image=Image.new("RGBA",(640,640))
    pen=ImageDraw.Draw(image)
    pen.rectangle((22,22,617,617),outline=ink+'6f',width=3)
    pen.line((22,22,617,617),fill=ink+'3f',width=3)
    pen.line((617,22,22,617),fill=ink+'3f',width=3)
    pen.rectangle((168,274,473,365),fill=paper,outline=ink+'8f',width=2)
    pen.text((320,320),"待放主图",fill=ink,font=board.font(42),anchor="mm")
    doc["image"]=rig.b64(image)
    return validated(doc)
