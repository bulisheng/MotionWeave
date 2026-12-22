"""Operating contract for role tasks shared by stdio and the desktop."""
from copy import deepcopy
import json
import base64
from pathlib import Path
from PIL import Image,ImageDraw
from studio.rig import require,InputError,decode_image,b64,encode_png
from studio.motion import enum,array,num
from . import brief,quality,production,layout,seeds,drawing
from toolkit.library import KINDS,validated

CLI_NAMES={"mw_roles","mw_brief","mw_brief_update","mw_reference_palette","mw_apply_brief","mw_task_plan",
           "mw_role_task","mw_review","mw_return","mw_variant","mw_art_sample","mw_art_handoff","mw_clean_export","mw_ground_variant","mw_blind_pair","mw_actor_library","mw_actor_pose","mw_kickoff","mw_contact","mw_pin_contact"}


def register(declare,spec,ID,REV,TEXT,TITLE,BOOL,LAYER_ID):
    short=lambda n:dict(type="string",maxLength=n)
    colors=array({"type":"string","pattern":"^#[A-Fa-f0-9]{6}$"},4,4)
    fields={k:short(n) for k,n in brief.FIELD_LENGTH.items()}
    changes=spec([],title=short(36),product=enum(*brief.PRODUCTS),medium=enum(*brief.MEDIA),colors=colors,
                 audience=short(96),use=short(150),subject=short(180),avoid=short(220),
                 constraints=short(180),voice=short(140),locks=array(enum(*brief.LOCKS),0,6),
                 cast=array(spec(["id","name"],id=LAYER_ID,**fields),1,16),active=LAYER_ID,
                 notes=spec([],**{k:short(240) for k in brief.JOBS}))
    task=dict(role=enum(*brief.ACTIONS),scope=enum(*dict.fromkeys(m for act in brief.ACTIONS.values() for m in act)),
              prompt=TEXT,revisionNote=short(280),direction=ID,id=ID,base=REV,clipName=LAYER_ID,layerId=LAYER_ID)
    from studio.motion import num
    contact=dict(id=ID,clip=TITLE,joint=LAYER_ID,relative=LAYER_ID,x=num(-2048,2048),y=num(-2048,2048))
    declare("mw_contact","Measure maximum and RMS drift of a bone-local contact point at 98 instants. Default relative to world. start/end are normalized. Does not infer physical contact.",
            ["id","clip","joint"],**contact,revision=REV,start=num(0,1),end=num(0,1))
    declare("mw_pin_contact","Make an independent character with a new clip. Translate one bone to keep a contact point stationary for the whole clip, in world or another bone's space. Inspect the result for stretching.",
            ["id","base","clip","joint"],**contact,base=REV,clipName=LAYER_ID)
    declare("mw_kickoff","Create a clean starting board with an embedded brief. Never brings sample art, copy or characters into a new project.",
            ["title","subject"],title=short(30),subject=short(168),audience=short(96),actorName=short(20),product=enum(*brief.PRODUCTS),
            medium=enum(*brief.MEDIA),role=enum(*brief.JOBS),colors=colors)
    declare("mw_actor_library","Find saved rigged artwork. Filter by exact project title and/or cast member ID. Returns available animation names.",
            [],project=short(36),member=LAYER_ID)
    declare("mw_actor_pose","Place an existing character pose on an independent copy of a board. id is the board. Source projects never change. Retain layout, text, action and colors.",
            ["id","base","actor"],id=ID,base=REV,actor=ID,actorRevision=REV,clip=TITLE,position=num(0,1))
    declare("mw_roles","List work roles, allowed output scopes, cast fields and art direction presets.")
    declare("mw_brief","Create a named project art brief. Colors are ordered paper, ink, accent, spot. Returns a versioned ID.",["preset"],preset=enum(*brief.BASES),changes=changes)
    declare("mw_brief_update","Edit a project brief or switch its active persona. Changing locked fields requires an explicit unlock first.",
            ["id","base","changes"],id=ID,base=REV,changes=changes)
    declare("mw_reference_palette","Extract four proposed swatches from a local reference in inbox. Never sends or saves the image.",
            ["file"],file=TEXT)
    declare("mw_apply_brief","Attach the selected brief to the specified work as a new revision. Re-ink supported character drawings, retain manual edits.",
            ["id","base","direction"],id=ID,base=REV,direction=ID)
    declare("mw_task_plan","Preview the filtered role brief and protected scope without calling a model. Provide id/base for a source document, or a direction ID. Repair requires layerId.",
            ["role","scope","prompt"],**task,provider=enum("local","codex"),modelName=TITLE)
    declare("mw_role_task","Run a scoped role task. Supply direction or a work with embedded brief via id/base. Repair requires layerId. Saves a separate work; the source is never overwritten. Codex must be explicitly enabled by the launcher.",
            ["role","scope","prompt"],**task,provider=enum("local","codex"),modelName=TITLE)
    declare("mw_review","Read automated checks, thumbnail metrics and stale review state. Cannot approve on a user's behalf.",["id"],id=ID,revision=REV,clip=TITLE)
    declare("mw_return","Mark a revision for changes with a specific note. Only a human in the desktop UI can mark a work approved.",
            ["id","base","note"],id=ID,base=REV,note=short(280))
    declare("mw_variant","Create another local composition with the same asset and copy. No model call.",
            ["id","composition"],id=ID,revision=REV,composition=enum(*layout.LAYOUTS))
    declare("mw_blind_pair","Make a standalone, randomized two-work blind review with local JSON opinions. The first id is the reference. Images only. No identifying project labels, no account or upload.",
            ["id","other","task"],id=ID,revision=REV,other=ID,otherRevision=REV,task=short(130),view=enum("web","app","poster","icon"),clip=TITLE,otherClip=TITLE,ground=enum("light","dark","paper"))
    declare("mw_ground_variant","Make a separate high-contrast ink variant for a vector character against a light or dark background. Preserves rig and clips.",
            ["id","ground"],id=ID,revision=REV,ground=enum("light","dark"))
    declare("mw_art_sample","Open a recorded example in the library: post, keeper and muhe are articulated characters; focus, letter, key and valley are boards. Town and windmill are game maps.",
            ["preset"],preset=enum("post","keeper","muhe","focus","letter","key","valley","town","windmill"))
    declare("mw_clean_export","Export art/engine assets without editable project files, work notes or review comments. Does not publish.",["id"],id=ID,revision=REV)
    declare("mw_art_handoff","Write an internal review packet with preview poses for the chosen clip, project brief and decisions. Never publishes.",
            ["id"],id=ID,revision=REV,clip=TITLE)


def example(key):
    if key in ('post','keeper','muhe'):return seeds.actor(key)
    if key=='town':return seeds.town()
    if key=='windmill':
        from studio.rig import ROOT
        return validated(json.loads((ROOT/'directions/windmill.json').read_text(encoding='utf8')))
    return seeds.canvas({"letter":"post","key":"keeper"}.get(key,key),published=True)


def creative(data):
    from toolkit import board
    doc=validated(data)
    if doc["format"]==brief.FORMAT:return doc
    require(doc.get('brief'),"请先给作品指定项目设定")
    return doc


def cli(lib,tool,arg,allow):
    if tool=="mw_roles":return brief.catalogue()
    if tool=="mw_kickoff":
        p=production.kickoff(arg['title'],arg.get('product','game'),arg['subject'],arg.get('audience',''),arg.get('medium','press'),
                             arg.get('role','character'),arg.get('actorName',''),arg.get('colors'))
        return lib.save(p)
    if tool=="mw_actor_library":
        from .actors import list_cast
        return dict(assets=list_cast(lib,arg.get('project'),arg.get('member')))
    if tool=="mw_actor_pose":
        from .actors import plate
        require(lib.revision(arg['id'])==arg['base'],"请先载入画板最新版本")
        candidate=plate(lib,lib.read(arg['id'],arg['base']),arg['actor'],arg.get('actorRevision'),arg.get('clip'),arg.get('position',0))
        return lib.save(candidate)
    if tool=="mw_art_sample":return lib.save(example(arg["preset"]))
    if tool=="mw_reference_palette":
        return quality.style_proof(decode_image(base64.b64encode(lib.inbox(arg["file"])).decode(),False))
    if tool=="mw_brief":
        doc=brief.get(arg["preset"]);doc.update(arg.get('changes',{}))
        return lib.save(doc)
    if tool in ("mw_task_plan","mw_role_task","mw_apply_brief"):
        source=None
        if 'id' in arg:
            require(arg.get("base")==lib.revision(arg["id"]),"请提供最新的作品 base 版本")
            source=lib.read(arg['id'],arg['base'])
        elif "base" in arg:raise InputError("base 需要搭配作品 ID")
        require('direction' in arg or source and source.get('brief'),"请选择项目设定，或带设定的作品及其最新版本")
        d=brief.validate(lib.read(arg['direction']) if 'direction' in arg else source['brief'])
        if tool=="mw_apply_brief":
            return lib.save(production.project_settings(source,d),arg["id"],arg["base"])
        payload=dict(arg,direction=d,doc=source)
        if tool=="mw_task_plan":return production.plan_task(payload)
        r=production.run_task(payload,allow)
        return {**lib.save(r['doc']),"generation":{k:v for k,v in r["info"].items() if k!="proof"}}
    key=arg["id"];doc=lib.read(key,arg.get('revision') or arg.get("base"))
    if tool=='mw_brief_update':
        require(doc['format']==brief.FORMAT,"只允许编辑设定")
        return lib.save(brief.save_changes(doc,dict(doc,**arg['changes'])),key,arg["base"])
    if tool=='mw_review':
        if KINDS[doc['format']]=='level':
            from toolkit.playtest import check
            return check(doc)
        return quality.audit(doc,False,arg.get('clip'))
    if tool=='mw_return':return lib.save(quality.sign(doc,"revise",[],arg["note"],quality.render_hash(doc)),key,arg['base'])
    if tool in ('mw_contact','mw_pin_contact'):
        from .contact import Probe,stabilize
        if tool=="mw_contact":return Probe(doc,arg).report()
        require(lib.revision(key)==arg["base"],"需要载入角色最新版")
        answer=stabilize(doc,arg)
        return dict(**lib.save(answer['doc']),before=answer['before'],after=answer['after'])
    if tool=="mw_blind_pair":
        from .panel import pair
        html=pair(doc,lib.read(arg['other'],arg.get('otherRevision')),arg["task"],arg.get('view','web'),
                  arg.get('clip'),arg.get('otherClip'),arg.get('ground','paper'))
        return lib.output("Compare","-review.html",html)
    if tool=="mw_ground_variant":
        from .finishing import adapt
        out,stats=adapt(doc,arg["ground"])
        return {**lib.save(out),"contrast":stats}
    if tool=='mw_variant':return lib.save(production.candidate(doc,arg["composition"]))
    if tool=="mw_clean_export":
        from .report import clean_package
        return lib.output(doc["name"],"-delivery.zip",clean_package(doc))
    if tool=="mw_art_handoff":
        from .report import packet
        return lib.output(doc["name"],"-review.zip",packet(doc,arg.get("clip")))
    raise InputError("未知的岗位命令")


def home_data():
    return dict(**brief.catalogue(),layouts=layout.LAYOUTS,buttons=layout.ACTIONS,human=quality.HUMAN,
                corrections=production.CORRECTIONS)


def api(op,body,lib):
    if op=="art-catalog":return home_data()
    if op in ("art-contact","art-pin"):
        from .contact import Probe,stabilize
        doc=validated(body['doc'])
        if op=='art-contact':return Probe(doc,body).report()
        return stabilize(doc,body)
    if op=="art-neutral":
        from .actors import neutral
        return dict(direction=neutral(validated(body["doc"])))
    if op=="art-frame":
        from .actors import frame
        im,p,name=frame(lib,body["actor"],body["revision"],body.get("clip"),body.get("position",0),480)
        return dict(image=b64(im),clip=name,ground=p.get('proofGround'),paper=p.get('brief',{}).get('colors',["#F3EBD6"])[0])
    if op=="art-place":
        from .actors import plate
        return dict(doc=plate(lib,validated(body["doc"]),body["actor"],body["revision"],body.get('clip'),body.get("position",0)))
    if op=="art-new":
        return dict(doc=production.kickoff(body["title"],body["product"],body["subject"],body["audience"],
                                         body["medium"],body["role"],body.get("actorName",""),body.get("colors")))
    if op=="art-original":
        doc=validated(body["doc"])
        if KINDS[doc['format']]=='board' and body.get('view'):
            from toolkit.board import render
            return dict(image=b64(render(doc,body["view"]).im))
        return dict(image=b64(quality.view_source(doc)))
    if op=="art-extract":
        doc=validated(body["doc"])
        require(doc.get('drawing',{}).get('keys'),"画板主图没有分件信息")
        return dict(doc=drawing.character(doc["drawing"],doc["brief"],"角色分件","恢复设定稿")[0])
    if op=="art-sample":return dict(doc=example(body["key"]))
    if op=="art-definition":return dict(direction=brief.validate(body["direction"]))
    if op=="art-palette":return quality.style_proof(decode_image(body["image"],False))
    if op=="art-apply":return dict(doc=production.project_settings(validated(body["doc"]),body["direction"]))
    if op=="art-plan":return production.plan_task(body)
    if op=="art-demo":
        from .finishing import recorded
        return recorded(validated(body['doc']))
    if op=="art-run":return production.run_task(body,body.get("confirmCloud") is True)
    if op=="art-options":return dict(options=production.preview_set(validated(body["doc"]),body.get('view','web')))
    if op=="art-pair":
        from .panel import pair
        return pair(lib.read(body["other"],body["revision"]),validated(body["doc"]),body["task"],body.get('view','web'),
                    body.get('otherClip'),body.get('clip'),body.get('ground','paper'),('库中版本','当前稿'))
    if op=="art-ground":
        from .finishing import adapt
        output,stats=adapt(validated(body["doc"]),body["ground"])
        return dict(doc=output,stats=stats)
    if op=="art-check":return quality.audit(validated(body["doc"]),True,body.get("clip"))
    if op=="art-review":
        p=validated(body["doc"])
        return dict(doc=quality.sign(p,body["state"],body.get("checked",[]),body.get("note",""),body["hash"]))
    if op=="art-clean":
        from .report import clean_package
        return clean_package(validated(body["doc"]))
    if op=="art-packet":
        from .report import packet
        return packet(validated(body["doc"]),body.get("clip"))
    if op=="art-preview":
        from toolkit import service
        doc=validated(body["doc"])
        hero=service.preview(doc,view=body.get('view','web'),position=body.get('position',.4),clip=body.get('clip'))
        hero.thumbnail((1280,900),Image.Resampling.LANCZOS)
        return dict(image=b64(hero),hash=quality.render_hash(doc))
    raise InputError("未知的美术操作")
