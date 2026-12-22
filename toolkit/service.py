"""Shared callable tool contract. All storage effects stay under the explicitly selected workspace."""
import base64
import io
import json
import re
from pathlib import Path
import zipfile
from PIL import Image
import numpy as np

from studio import director,pack,rig,importers
from studio.models import infer,status,DEFAULTS
from studio.rig import require,InputError,word,b64,encode_png,decode_image
from studio.motion import enum,array,num,compile_clip,easy,ACTIONS
from app import operation as actor_op
from . import playtest,board,scene,paint,mesh,world_export,surface_export,spineio,choreography,illustration
from .library import KINDS,validated,json_bytes

TEXT={"type":"string","minLength":1,"maxLength":900}
TITLE={"type":"string","minLength":1,"maxLength":40}
BOOL={"type":"boolean"}
ID={"type":"string","pattern":"^mw[a-f0-9]{14}$"}
REV=num(1,9999999,True)
INDEX=num(0,scene.N-1,True)
LAYER_ID={"type":"string","pattern":"^[a-zA-Z][a-zA-Z0-9_-]{0,47}$"}

def spec(required=(),**properties):
    return dict(type="object",properties=properties,required=list(required),additionalProperties=False)


PATCH=spec(["op"],op=enum("paint","object","place","delete","layer","spawn","exit","style","reorder","drop-layer"),
           i=INDEX,j=INDEX,kind=TITLE,id=LAYER_ID,z=num(0,5,True),scale=num(.05,5),dx=num(-300,300),dy=num(-300,300),
           x=num(-8192,8192),y=num(-8192,8192),solid=BOOL,visible=BOOL,alpha=num(0,1),depth=num(0,2.5),
           index=num(0,17,True),theme=enum(*scene.THEMES),title=TITLE)
PATCH_BOARD=spec([],brand=TITLE,overline=TITLE,title1=TITLE,title2=TITLE,description=TEXT,button=TITLE,
                 palette=enum(*board.PALETTE),layout=enum("split","centered"),subject=enum(*scene.THEMES),scale=num(.45,1.5),title=TITLE,
                 composition=enum("folio","cover","utility"),action=enum("timer","poster","subject","none"),minutes=num(1,90,True),iconLayers=array(LAYER_ID,0,14))
AI_FIELDS=dict(prompt=TEXT,provider=enum("codex","local"),modelName={"type":"string","maxLength":65})
TOOLS={}
def declare(tool_name,desc,required=(),**params):
    TOOLS[tool_name]=dict(name=tool_name,description=desc,inputSchema=spec(required,**params))

declare("mw_game_start","Start an empty game map with a new brief and no sample artwork.",["title","subject"],
        title=TITLE,subject=TEXT,medium=enum('press','pixel','pen','cel'),role=enum('character','scene'),audience=TEXT,actorName=TITLE)
declare("mw_design_guide","Read design and psychology cards with references and practical game checks.")
declare("mw_level_create","Snapshot a map and an editable actor or baked mesh as a separate playtest. size is the longest side in pixels, pace is seconds per tile, follow controls parallax.",
        ["world","actor"],world=ID,actor=ID,worldRevision=REV,actorRevision=REV,clip=TITLE,title=TITLE,
        **{k:num(*v) for k,v in playtest.LIMITS.items()})
declare("mw_level_check","Measure occlusion and luma separation along the selected route. The numbers locate places for human inspection.",
        ["id"],id=ID,revision=REV,samples=num(3,25,True))
declare("mw_status","Show available local programs, allowed providers and the selected workspace. No generation.")
declare("mw_list","List saved projects, latest revisions and importable inbox files. No image or prompt content.")
declare("mw_create","Create a named preset without a model call. For map or board choose a built-in preset. For character choose milo, nova, cloud, ranger or vision.",
        ["kind"],kind=enum("character","map","board"),preset=TITLE,title=TITLE)
declare("mw_generate","Generate a new map, marketing board, character kit or free illustration. Uses local Qwen unless provider is explicit. Codex requires opt-in when the server starts. No file uploads.",
        ["kind","prompt"],kind=enum("map","board","character","illustration"),**AI_FIELDS)
declare("mw_inspect","Get project structure, revisions, editable cells/objects, animation names and validation results. Never returns source images.",
        ["id"],id=ID,revision=REV)
declare("mw_import","Import an inbox file. Accepts a MotionWeave project, PSD/PNG or single-page Spine JSON/atlas/PNG ZIP. For a 4.2 single-skin region ZIP with loose images set asRig=true to recover editable parts and clips. Mesh mode uses one clip and optional PMA.",
        ["file"],file=TEXT,clip=TITLE,samples=num(16,256,True),pma=BOOL,loop=BOOL,asRig=BOOL)
declare("mw_spine_clips","Read supported animation names and runtime version from a ZIP in the inbox. No generation.",
        ["file"],file=TEXT)
declare("mw_map_patch","Apply a batch atomically against the current revision. paint needs i,j,kind grass/path/stone/water/bridge/void or z. place needs id,kind,i,j. layer accepts depth,visible,alpha. Use spawn/exit with i,j. reorder needs layer id,index. List known object kinds via mw_status.",
        ["id","base","operations"],id=ID,base=REV,operations=array(PATCH,1,128))
declare("mw_map_check","Check collision, route, endpoint reachability and terrain height changes.",
        ["id"],id=ID,revision=REV)
declare("mw_attach","Use a PNG from inbox as a parallax layer or reusable tile prop (asProp=true) on a map or replace the hero illustration on a board. No uploads.",
        ["id","base","file"],id=ID,base=REV,file=TEXT,depth=num(0,2.5),title=TITLE,asProp=BOOL)
declare("mw_board_patch","Update page copy, layout, palette or size. Text is escaped in SVG and web output.",
        ["id","base","changes"],id=ID,base=REV,changes=PATCH_BOARD)
declare("mw_repurpose","Make an independent marketing board from a map, mesh clip or animated character. Keeps original unchanged.",
        ["id"],id=ID,revision=REV,palette=enum(*board.PALETTE),position=num(0,1),clip=TITLE)
declare("mw_board_art","Draw a transparent original vector illustration on a board using an explicitly authorized Codex subscription. Exports editable SVG and raster assets. Does not send the existing art or copy.",
        ["id","base","prompt"],id=ID,base=REV,prompt=TEXT,modelName=TITLE)
declare("mw_animate","Add a new animation to a character. Use preset with move, or motion/keys with an explicit prompt. Existing clips remain.",
        ["id","base","mode","name"],id=ID,base=REV,mode=enum("preset","motion","keys"),name=LAYER_ID,move=enum(*ACTIONS[:-1]),
        seconds=num(.3,15),side=enum("left","right","both"),times=num(1,6,True),loop=BOOL,**AI_FIELDS)
declare("mw_key","Set one character key at a time in seconds, including relative rotation and scale. Existing frame replaced only in new revision.",
        ["id","base","clip","bone","t"],id=ID,base=REV,clip=TITLE,bone=LAYER_ID,t=num(0,60),
        x=num(-8192,8192),y=num(-8192,8192),r=num(-720,720),sx=num(.02,10),sy=num(.02,10))
declare("mw_surface_edit","Edit baked mesh timing, intensity, reflection or neutralize attachments. Writes new revision.",
        ["id","base"],id=ID,base=REV,seconds=num(.1,180),intensity=num(0,2.5),loop=BOOL,mirror=BOOL,muted=array(TEXT,0,200))
declare("mw_preview","Render the requested project to a new local PNG. position is normalized. Map look is pixel parallax offset.",
        ["id"],id=ID,revision=REV,view=enum(*board.SIZES),position=num(0,1),clip=TITLE,x=num(-90,90),y=num(-54,54))
declare("mw_export","Write a new archive or portable source file in exports. both, unity, godot apply to game levels/maps/surfaces. A character archive always contains Spine 4.2 and both engines. Boards export all sizes.",
        ["id"],id=ID,revision=REV,format=enum("both","unity","godot","project","zip"),clip=TITLE)
declare("mw_restore","Restore a previous revision as a new head, leaving the full history intact.",
        ["id","base","revision"],id=ID,base=REV,revision=REV)
declare("mw_focus","Request a running studio in the same workspace to display or play a saved project. Poll mw_receipt to verify. Unsaved edits are protected.",
        ["id","action"],id=ID,action=enum("open","play","pause","seek","look","layout","role"),position=num(0,1),clip=TITLE,
        role=enum("director","character","animator","illustrator","interface","scene","review"),
        x=num(-90,90),y=num(-54,54),view=enum(*board.SIZES))
declare("mw_compare","Compare two stored surface motions at equal normalized phase. Reports alpha IoU, premultiplied RGB error and common joint error for matching skeletons.",
        ["id","other"],id=ID,other=ID,revision=REV,otherRevision=REV,samples=num(4,48,True))
declare("mw_receipt","Read the acknowledgement for a previous mw_focus command.",
        ["uid"],uid={"type":"string","pattern":"^[0-9]{20}-[0-9a-f]{10}$"})


BIND=spec(["joint","role","side"],joint=TEXT,role=enum(*choreography.ROLES),side={"type":"integer","enum":[1,-1],"minimum":-1,"maximum":1},
          weight=num(.05,2),lag=num(0,.4))
declare("mw_surface_motion","Generate a separate motion from the source setup only. Map abstract part roles to local joints. No images, original names or source keys sent to the model.",
        ["id","prompt"],id=ID,revision=REV,binding=array(BIND,1,192),loop=BOOL,**AI_FIELDS)


from artroom import commands as studio3
studio3.register(declare,spec,ID,REV,TEXT,TITLE,BOOL,LAYER_ID)


def check(value,schema,path="input"):
    kind=schema["type"]
    if kind=="object":
        require(isinstance(value,dict),path+" 应为对象")
        fields=schema["properties"]
        require(not set(value)-set(fields),path+" 包含不支持的参数")
        for key in schema["required"]:require(key in value,path+" 缺少 "+key)
        for k,v in value.items():check(v,fields[k],path+"."+k)
    elif kind=="array":
        require(type(value) is list and schema["minItems"]<=len(value)<=schema["maxItems"],path+" 数组长度不正确")
        for row in value:check(row,schema["items"],path+"[]")
    elif kind=="string":
        require(type(value) is str and schema.get("minLength",0)<=len(value)<=schema.get("maxLength",3000),path+" 字符串长度不正确")
        if "enum" in schema:require(value in schema["enum"],path+" 取值不在允许范围")
        if "pattern" in schema:require(re.fullmatch(schema["pattern"],value),path+" 格式不正确")
    elif kind=="boolean":require(type(value) is bool,path+" 应为布尔值")
    else:
        if "enum" in schema:require(value in schema["enum"],path+" 枚举值错误")
        require((type(value) is int or (kind=="number" and type(value) is float)) and schema["minimum"]<=value<=schema["maximum"],path+" 数值类型或范围不正确")


def actor_image(p,clip=None,position=.4,size=640):
    c=next((c for c in p["clips"] if c["name"]==clip),None) if clip else p["clips"][0]
    require(c is not None,"动画不存在")
    l,b,r,t=rig.bounds(p,c)
    z=.88*size/max(r-l,t-b)
    pose=rig.pose(p,c,c["duration"]*position)
    img=Image.new("RGBA",(size,size))
    for part in p["parts"]:
        tex=decode_image(part["image"])
        a,b0,c0,d,x,y=rig.compose(pose[part["bone"]],rig.affine(part["x"],part["y"],part["r"]))
        f=np.array([[a,c0,x],[b0,d,y],[0,0,1]])
        view=np.array([[z,0,(size-z*(l+r))/2],[0,-z,(size+z*(b+t))/2],[0,0,1]])
        local=np.array([[part["w"]/tex.width,0,-part["w"]/2],[0,-part["h"]/tex.height,part["h"]/2],[0,0,1]])
        matrix=np.linalg.inv(view@f@local)
        img.alpha_composite(tex.transform(img.size,Image.Transform.AFFINE,matrix[:2].flatten(),Image.Resampling.BICUBIC))
    return img


def preview(p,view="web",position=.4,clip=None,x=0,y=0,**_):
    tag=KINDS[p["format"]]
    require(tag!='direction','项目设定可用 mw_inspect 查看')
    if tag=="level":return playtest.View(p).render(position)[0]
    if tag=="map":return paint.compose(p,pan=(x,y))
    if tag=="board":return board.render(p,view).im
    if tag=="surface":return surface_export.thumbnail(p,position)
    return actor_image(p,clip,position)


def export_bytes(p,fmt="both",initial=None):
    tag=KINDS[p["format"]]
    if fmt=="project":
        return json_bytes(p),dict(level=".mwlevel.json",direction=".mwbrief.json",map=".mwmap.json",board=".mwboard.json",surface=".mws.json",character=".mw.json")[tag]
    mode="both" if fmt=="zip" else fmt
    if tag=='direction':return json_bytes(p),'.mwbrief.json'
    if tag=="level":return playtest.package(p,mode),".zip"
    if tag=="map":return world_export.package(p,mode),".zip"
    if tag=="board":return board.package(p),".zip"
    if tag=="surface":return surface_export.package(p,mode),".zip"
    return pack.package(p,initial),".zip"


def imported(payload):
    # A file can carry feedback. An external approval is never a local review.
    require(isinstance(payload,dict) and type(payload.get("signoff",{})) is dict,"工程内容无效")
    if payload.get('format')==playtest.FORMAT:
        for key in ('actor','world'):
            item=payload.get(key)
            require(isinstance(item,dict),"关卡数据缺少素材")
            if isinstance(item.get('signoff'),dict) and item['signoff'].get('state')=='approved':
                item.pop('signoff')
    if payload.get("signoff",{}).get("state")=="approved":
        payload.pop("signoff")
    return validated(payload)


def from_file(name,raw,options=None):
    args=options or {}
    ext=Path(name).suffix.lower()
    if args.get('asRig'):
        require(ext==".zip","可编辑分件回导需要含区域附件和独立图片的 Spine 4.2 ZIP")
        require(not args.get('clip'),"分件回导将打开全部动作，请勿同时指定单段")
        try:return importers.spine_zip(raw)
        except KeyError as exc:raise InputError("ZIP 缺少 4.2 区域附件或独立图片。可以改用网格导入。") from exc
    if ext==".json":return imported(json.loads(raw.decode("utf-8-sig")))
    if ext==".psd":return importers.psd(raw)[0]
    if ext in (".png",".webp",".jpg",".jpeg"):
        return importers.aligned([dict(name=name,image=base64.b64encode(raw).decode())])
    require(ext==".zip","请选择工程 JSON、PNG、PSD 或 ZIP")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        choices={"Map.mwmap.json","clip.mws.json","design.mwboard.json"} & set(z.namelist())
        if len(choices)==1:
            key=choices.pop()
            require(z.getinfo(key).file_size<=64*1024*1024,"工程过大")
            return imported(json.loads(z.read(key)))
    return spineio.import_zip(raw,args.get("clip"),args.get("samples",128),args.get("loop",True),args.get("pma"),
                              "Surface")


def attach(doc,im,title="自定义图层",depth=.6,as_prop=False):
    require(im.getbbox(),"素材全透明")
    if doc['format']==board.FORMAT:
        im.thumbnail((2400,2400),Image.Resampling.LANCZOS)
        doc.pop('illustration',None)
        doc.pop("drawing",None);doc.pop("iconLayers",None);doc.pop("sourcePose",None);doc.pop('origin',None);doc.pop('placeholder',None)
        doc.update(image=b64(im),scale=1)
    elif doc['format']==scene.FORMAT:
        im.thumbnail((1536,1536),Image.Resampling.LANCZOS)
        n=next(i for i in range(1,256) if "user"+str(i) not in doc['textures'])
        key="user"+str(n)
        doc["textures"][key]=b64(im)
        if as_prop:return validated(doc)
        doc["layers"].append(dict(id="plate"+str(n),label=word(title,24),visible=True,depth=depth,alpha=1,texture=key,
                                  x=640,y=410,scale=min(1,1280/im.width,820/im.height)))
    else:raise InputError("仅地图与画板支持附加图片")
    return validated(doc)


def repurpose(doc,palette="lake",position=.4,clip=None):
    kind=KINDS[doc['format']]
    if kind=="map":im=paint.compose(doc,only={"land","props"})
    elif kind=="surface":
        c=doc["clip"]
        tex=mesh.rig_texture(decode_image(doc["texture"]),doc["pma"])
        im=mesh.as_image(mesh.render(c,mesh.sample(c,position),tex,mesh.viewport([c],920,920)))
    elif kind=="character":im=actor_image(doc,clip,position,1024)
    else:raise InputError("请选择地图或角色")
    require(im.getbbox(),"当前素材为空")
    b=board.make(board.PRESETS.get(palette,board.DEFAULT))
    b.update(title=(doc["title"]+" · 画板")[:40],name="Visual",palette=palette,brand=doc["title"][:12])
    if doc.get("brief"):
        from artroom.production import carry
        b=carry(b,doc)
    out=attach(b,im.crop(im.getbbox()))
    if doc.get('brief'):
        from artroom import quality
        out['origin']=quality.render_hash(doc)
    return out


def preserve_intent(plan,brief,design):
    """One unambiguous environment request takes precedence over the generated enum."""
    result=dict(plan)
    cleaned=re.sub(r"(?:不要|避免|不用|去掉|不需要|排除|别用|不要用)[^，,。、;；]{1,10}","",brief.lower())
    words={"snow":r"雪地|雪景|积雪|白雪|冬日|雪山|winter|snow","night":r"夜晚|夜色|入夜|夜游|星空|夜景|night",
           "dawn":r"樱花|粉色花海|春樱|cherry blossom","ember":r"红枫|秋日|秋天|秋季|autumn","jade":r"绿谷|青翠|青山绿水|翠绿|green valley"}
    found=[k for k,pattern in words.items() if re.search(pattern,cleaned)]
    if len(found)==1:result["subject" if design else "theme"]=found[0]
    if not design:
        if type(plan.get("features")) is list:
            result["features"]=list(dict.fromkeys(plan['features']))
        if re.search(r"不要水域|不要河流|干旱|无水地图",brief):result["water"]="dry"
    return result


def generate(kind,prompt,provider,model=None):
    require(provider in ("local","codex"),"自动化只允许本地模型或已授权的 Codex")
    if kind in ("map","board"):
        design=kind=="board"
        plan,meta=infer(provider,model,board.PROMPT if design else scene.DIRECT,prompt,
                        board.schema() if design else scene.map_schema())
        adjusted=preserve_intent(plan,prompt,design)
        return (board.make(adjusted) if design else scene.make(adjusted)),dict(**meta,plan=plan,applied=adjusted)
    result=director.generate(dict(mode="illustrate" if kind=="illustration" else "design",
                                 prompt=prompt,provider=provider,model=model,confirmCloud=provider=="codex"))
    return result["project"],result["info"]


def preset(kind,key):
    if kind=="map":
        if key=="blank":return scene.blank()
        require((key or "jade") in scene.PRESETS,"未知地图预设")
        return scene.make(scene.PRESETS[key or "jade"])
    if kind=="board":
        require((key or "lake") in board.PRESETS,"未知画板预设")
        return board.make(board.PRESETS[key or "lake"])
    return actor_op("/api/example",dict(key=key or "milo"))["project"]


def available():
    return dict(models=DEFAULTS,installed=status(),themes={k:v[0] for k,v in scene.THEMES.items()},
                tiles=scene.TILES,props=scene.PROPS,solid=sorted(scene.SOLID),boards=board.SIZES,palettes=board.PALETTE,
                mapPresets=[*scene.PRESETS,'blank'],boardPresets=list(board.PRESETS),
                surfaceVersion=["3.8","4.2","4.3"])


def execute(lib,name,req,allow_cloud=False):
    require(name in TOOLS,"未知工具")
    check(req,TOOLS[name]["inputSchema"])
    if name=="mw_game_start":
        from artroom.production import game_start
        return lib.save(game_start({"role":"character","medium":"press",**req}))
    if name=="mw_design_guide":
        from artroom.game_design import cards
        return dict(cards=cards())
    if name=="mw_level_create":
        p=playtest.create(lib.read(req['world'],req.get('worldRevision')),lib.read(req['actor'],req.get('actorRevision')),req)
        return lib.save(p)
    if name=="mw_level_check":
        p=lib.read(req["id"],req.get("revision"))
        require(p["format"]==playtest.FORMAT,"请选择关卡")
        return playtest.check(p,req.get("samples",9))
    if name in studio3.CLI_NAMES:return studio3.cli(lib,name,req,allow_cloud)
    if name=="mw_status":return dict(**available(),cloudEnabled=allow_cloud,workspace=str(lib.root))
    if name=="mw_list":
        return dict(projects=lib.list(),inbox=[p.name for p in lib.path('inbox').iterdir() if p.is_file() and not p.is_symlink()])
    if name=="mw_receipt":return lib.ack(req['uid'])
    if name=="mw_create":
        p=preset(req['kind'],req.get("preset"))
        if "title" in req:p["title"]=req["title"]
        return lib.save(p)
    provider=req.get("provider","local")
    require(provider!="codex" or allow_cloud,"此入口默认关闭云调用，需由启动者显式启用订阅")
    if name=="mw_generate":
        p,report=generate(req["kind"],req["prompt"],provider,req.get('modelName'))
        return dict(**lib.save(p),generation=report)
    if name=="mw_import":return lib.save(from_file(req["file"],lib.inbox(req["file"]),req))
    if name=="mw_spine_clips":
        reader=spineio.Reader(*spineio.extract(lib.inbox(req["file"])))
        return dict(names=list(reader.clips),version=reader.version,slots=len(reader.slots),bones=len(reader.bones))
    key=req["id"]
    if name=="mw_focus":
        require((req["action"]=="role")==("role" in req),"action=role 需要指定工作角色，其他动作不能带 role")
        return lib.send(key,req['action'],{k:v for k,v in req.items() if k not in ('id','action')})
    rev=req.get("revision") or req.get("base") or lib.revision(key)
    p=lib.read(key,rev)
    kind=KINDS[p["format"]]
    if name=="mw_inspect":
        result=lib.read(key,rev,False)
        result['versions']=lib.versions(key)
        if kind=='level':result['playtest']=playtest.details(p)
        if kind=='direction':result['direction']=p
        if p.get('brief'):result['direction']=p['brief']
        if p.get('drawing'):result['artLayers']=[dict(id=l['id'],label=l['label'],marks=len(l['marks'])) for l in p['drawing']['layers']]
        if kind=="map":result.update(structure={k:v for k,v in p.items() if k!="textures"},textures=list(p["textures"]))
        if kind=="board":result['structure']={k:v for k,v in p.items() if k!='image'}
        if kind=="surface":result.update(joints=p["clip"]["ids"],attachments=list(p["clip"]["keys"]),binding=p.get('binding',[]))
        if kind=="character":result.update(joints=p['bones'],segments=[{k:c[k] for k in ("name","duration","loop")} for c in p["clips"]])
        return result
    if name=='mw_compare':
        return mesh.compare(p,lib.read(req['other'],req.get('otherRevision')),req.get('samples',12))
    if name=="mw_surface_motion":
        require(kind=="surface","请选择网格工程")
        result,info=choreography.direct(p,req['prompt'],provider,req.get('modelName'),req.get('loop',True),req.get('binding'))
        return dict(**lib.save(result),generation=info)
    if name=="mw_preview":return lib.output(p["name"],".png",encode_png(preview(p,**req)))
    if name=="mw_export":
        data,ext=export_bytes(p,req.get('format','both'),req.get('clip'))
        return lib.output(p['name'],ext,data)
    if name=="mw_restore":return lib.save(p,key,req["base"])
    if name=="mw_repurpose":return lib.save(repurpose(p,req.get('palette','lake'),req.get('position',.4),req.get('clip')))
    if name=="mw_attach":
        tex=decode_image(base64.b64encode(lib.inbox(req['file'])).decode(),False)
        p=attach(p,tex,req.get('title','外部图片'),req.get('depth',.6),req.get("asProp",False))
    elif name=="mw_map_check":
        require(kind=="map","请选择地图")
        return scene.audit(p)
    elif name=="mw_map_patch":
        require(kind=="map","请选择地图")
        p=scene.edit(p,req['operations'])
    elif name=="mw_board_art":
        require(allow_cloud,"当前自动化未启用 Codex 订阅，未发出请求")
        require(kind=="board" and lib.revision(key)==rev,"请选择画板最新版本")
        require('art' not in p.get('brief',{}).get('locks',[]),'主视觉锁定中，未调用模型')
        art,info=infer("codex",req.get("modelName"),illustration.SYNTAX,req["prompt"],illustration.schema())
        p.pop('drawing',None);p.pop('iconLayers',None);p.pop('origin',None);p.pop("sourcePose",None)
        p.pop("image",None);p.pop('placeholder',None)
        p.update(illustration=illustration.validate(art),scale=1)
        return dict(**lib.save(p,key,rev),generation=info)
    elif name=="mw_board_patch":
        require(kind=="board","请选择画板")
        changes=req['changes']
        if p.get('brief'):
            require(not {'layout','palette'}&set(changes),"新版画板请用 composition 调整构图，色板通过项目设定修改")
        else:
            require(not {'composition','action','minutes','iconLayers'}&set(changes),"请先给旧画板应用项目设定")
        if changes.get("iconLayers")==[]:p.pop("iconLayers",None)
        p.update(changes)
    elif name=="mw_surface_edit":
        require(kind=="surface","请选择网格动画")
        p=mesh.adjust(p,**{k:v for k,v in req.items() if k not in ('id','base')})
    elif name=="mw_animate":
        require(kind=="character","请选择角色工程")
        require(lib.revision(key)==rev,"版本已更新，请先复查")
        require(req['name'].lower() not in {c['name'].lower() for c in p['clips']},"片段重名")
        if req["mode"]=="preset":
            require(req.get("move"),"请选择基础动作")
            c,warnings=compile_clip(p,easy(req['move'],req.get('seconds',2),req.get('side','right'),req.get('times',1),loop=req.get('loop',True)),req["name"])
        else:
            data=director.generate(dict(mode=req['mode'],project=p,prompt=req.get('prompt',''),name=req['name'],
                                        provider=provider,model=req.get('modelName'),confirmCloud=allow_cloud))
            c,warnings=data['clip'],data['warnings']
        p['clips'].append(c)
        return dict(**lib.save(p,key,rev),warnings=warnings)
    elif name=="mw_key":
        require(kind=="character","请选择角色")
        c=next((o for o in p['clips'] if o['name']==req['clip']),None)
        require(c and req['t']<=c['duration'] and req['bone'] in [b['id'] for b in p['bones']],"片段、时间或骨骼不存在")
        frames=c['tracks'].setdefault(req["bone"],[])
        t=req["t"]
        pose={**rig.sample(frames,t),"t":t,**{k:req[k] for k in rig.FIELDS if k in req}}
        frames[:]=[f for f in frames if abs(f["t"]-t)>.00001]+[pose]
        frames.sort(key=lambda q:q['t'])
    else:raise InputError("未处理的工具")
    return lib.save(p,key,rev)
