"""A self-contained game scene. Same route, timing and sorting model for browser, probes and both engines."""
from PIL import Image
import numpy as np
from studio import rig
from studio.rig import require,number,identifier,word,decode_image,encode_png
from studio.pack import dumps
from . import scene,mesh,paint,world_export

FORMAT='mw-level-1'
DEFAULTS=dict(size=108,lift=0,pace=.46,follow=.15)
LIMITS=dict(size=(28,260),lift=(-32,180),pace=(.12,2),follow=(0,.4))

def validate(doc):
    require(type(doc) is dict and doc.get("format")==FORMAT,"请选择关卡工程")
    from .library import validated
    world=doc["world"];actor=doc["actor"]
    require(isinstance(world,dict) and world.get("format")==scene.FORMAT,"请选择一份地图")
    require(isinstance(actor,dict) and actor.get("format") in (rig.FORMAT,mesh.FORMAT),"需要可编辑的骨骼角色或网格动作")
    world=validated(world)
    actor=validated(actor)
    require(actor.get('boundMember') in (None,actor.get('brief',{}).get('active')),'档案与绑定不一致，请切回原角色后试走')
    is_mesh=actor["format"]==mesh.FORMAT
    clip=doc.get("clip") or ("surface" if is_mesh else actor['clips'][0]['name'])
    require(clip in (['surface'] if is_mesh else [c['name'] for c in actor['clips']]),"动作片段不存在")
    opts={k:number(doc.get(k,default),*LIMITS[k]) for k,default in DEFAULTS.items()}
    return dict(format=FORMAT,name=identifier(doc.get('name','Playtest')),title=word(doc.get('title') or
                (actor["title"][:17]+' · '+world["title"][:17]),40),clip=clip,world=world,actor=actor,**opts)

def create(world,actor,options):
    return validate(dict(format=FORMAT,world=world,actor=actor,**{k:options[k] for k in (*DEFAULTS,'clip','title') if k in options}))

def details(p):
    hero=p["actor"]
    check=scene.audit(p['world'])
    path=check['path']
    positions={(k['i'],k['j']):k for k in check['nodes']}
    route=[positions[tuple(pair)] for pair in path]
    surface=hero['format']==mesh.FORMAT
    if surface:
        length=hero['clip']['duration']
        view=mesh.viewport([hero["clip"]],512,512)
        scale=p["size"]/(.93*512)
        # Baked surface positions are centered and normalized to the same square.
        upper=max(max(v["vertices"][1::2]) for frame in hero['clip']['frames'] for v in frame['visible'] if v['rgba'][3]>=.01)
        x,y=0.,-(upper-view[3])*view[4]*scale
        loop=hero['loop']
    else:
        clip=next(c for c in hero['clips'] if c['name']==p['clip'])
        length=clip['duration'];loop=clip['loop'];view=None
        l,b,r,t=rig.bounds(hero,clip)
        scale=p['size']/max(1,r-l,t-b)
        x,y=-(l+r)*scale*.5,b*scale
    depths={v['id']:v['depth'] for v in p['world']['layers']}
    return dict(route=route,check=check,scale=scale,ox=x,oy=y-p['lift'],view=view,clip=p["clip"],duration=length,
                loop=loop,pace=p["pace"],follow=p["follow"],land=depths["land"],props=depths["props"],
                length=max(0,len(route)-1)*p["pace"],surface=surface)

def at(data,phase):
    require(data['check']['ok'] and len(data['route'])>=2,'、'.join(data['check']['issues']) or '先连通入口和出口')
    phase=number(phase,0,1)
    steps=len(data['route'])-1
    f=phase*steps
    i=min(int(f),steps-1)
    a,b=data['route'][i:i+2]
    x,y=[a[k]+(b[k]-a[k])*(f-i) for k in ('x','y')]
    u=max(-78,min(78,(x-640)*data["follow"]));v=max(-46,min(46,(y-410)*data["follow"]))
    t=data['length']*phase
    t=(t%data['duration']) if data['loop'] else min(t,data['duration'])
    return dict(phase=phase,seconds=phase*data['length'],step=round(f),x=x-u*data['land']+data['ox'],
                y=y-v*data['land']+data['oy'],pan=(u,v),base=y+v*(data['props']-data['land']),clipTime=t)

def ready(p):
    data=details(p)
    require(data['check']['ok'] and data['length']>0,'、'.join(data['check']['issues']) or '路线为空')
    return data

def assemble(p):
    data=details(p)
    return dict(info=data,scene=world_export.preview(p["world"]))

class View:
    def __init__(self,p):
        self.p=p
        self.d=ready(p)
        self.sort=[]
        world=p['world']
        art=paint.build(world)
        data=world_export.world_data(world,art)
        self.default=data['actorBase'];self.props=data['props']
        for sp in data['pictures']:
            layer=world['layers'][sp['group']]
            if not layer['visible'] or not layer['alpha']:continue
            im=art[0][sp['key']]
            if im.size!=(sp['w'],sp['h']):
                im=im.resize((sp['w'],sp['h']),Image.Resampling.BILINEAR)
            if layer["alpha"]<1:
                im=im.copy();im.putalpha(im.getchannel('A').point(lambda x:round(x*layer['alpha'])))
            self.sort.append((sp,layer['depth'],im))
        self.hero=p['actor']
        if self.d['surface']:
            self.texture=mesh.rig_texture(decode_image(self.hero["texture"]),self.hero['pma'])
        else:
            self.texture={v['id']:decode_image(v['image']) for v in self.hero['parts']}
            self.clip=next(c for c in self.hero['clips'] if c['name']==p['clip'])

    def figure(self,pos):
        hero=self.hero;s=self.d['scale'];t=pos['clipTime']
        # A small local canvas keeps the cost independent of the map size.
        side=round(self.p['size']*1.45)+12
        if self.d['surface']:
            c=hero['clip']
            im=mesh.as_image(mesh.render(c,mesh.sample(c,t/c['duration']),self.texture,self.d['view']))
            art=im.resize((max(1,round(512*s)),)*2,Image.Resampling.LANCZOS)
            return art,(round(pos['x']-art.width/2),round(pos['y']-art.height/2))
        world=rig.pose(hero,self.clip,t)
        out=Image.new("RGBA",(side,side))
        center=side/2-self.d["ox"]
        # Center on the animation envelope, keeping even wide, short actors inside the patch.
        l,b,r,top=self.bounds
        base=side/2+(b+top)*s*.5
        for part in hero["parts"]:
            tex=self.texture[part["id"]]
            a,m,c,d,x,y=rig.compose(world[part["bone"]],rig.affine(part["x"],part["y"],part["r"]))
            local=np.array([[part["w"]/tex.width,0,-part["w"]/2],[0,-part["h"]/tex.height,part["h"]/2],[0,0,1.]])
            mat=np.array([[s,0,center],[0,-s,base],[0,0,1]])@np.array([[a,c,x],[m,d,y],[0,0,1]])@local
            out.alpha_composite(tex.transform(out.size,Image.Transform.AFFINE,np.linalg.inv(mat)[:2].flatten(),Image.Resampling.BICUBIC))
        return out,(round(pos['x']-center),round(pos['y']-base))

    @property
    def bounds(self):
        if not hasattr(self,'_bounds'):self._bounds=rig.bounds(self.hero,self.clip)
        return self._bounds

    def render(self,phase,metrics=False):
        pos=at(self.d,phase)
        order=self.default
        for k in self.props:
            if k['y']<=pos['base']:order=k['order']+1
        fore=Image.new('RGBA',(1280,820))
        back=Image.new('RGBA',fore.size)
        x,y=pos['pan']
        for sp,z,im in self.sort:
            target=back if sp['order']<order else fore
            target.alpha_composite(im,(round(sp['x']-x*z),round(sp['y']-y*z)))
        figure,offset=self.figure(pos)
        if metrics:
            r=(*offset,offset[0]+figure.width,offset[1]+figure.height)
            bg=np.asarray(back.crop(r).convert('RGB'),dtype=float)
            mask=np.asarray(figure.getchannel('A'),dtype=float)/255
            transmission=1.-np.asarray(fore.crop(r).getchannel('A'),dtype=float)/255
            canvas=Image.new('L',fore.size,255)
            transmission*=np.asarray(canvas.crop(r),dtype=float)/255
            visible=mask*transmission
            delta=abs((np.asarray(figure.convert('RGB'),dtype=float)-bg)@np.array([.2126,.7152,.0722]))
            pos['visible']=round(float(visible.sum()/max(1,mask.sum())),4)
            pos['luma']=round(float((delta*visible).sum()/max(1,visible.sum())),2)
            pos['pixels']=int(visible.sum())
        back.alpha_composite(figure,offset)
        back.alpha_composite(fore)
        return back,pos

def check(p,n=9,images=False):
    require(type(n) is int and 3<=n<=25,"取样点数为 3 至 25")
    d=details(p);nav=d['check']
    out=dict(ok=nav["ok"],issues=nav['issues'],steps=len(d['route']),duration=d['length'],samples=[])
    if not nav["ok"]:return out
    view=View(p)
    for i in range(n):
        frame,row=view.render(i/(n-1),True)
        if images:
            frame.thumbnail((264,170))
            row['image']=rig.b64(frame)
        out['samples'].append(row)
    worst=min(out["samples"],key=lambda r:r["visible"])
    out.update(minVisible=worst['visible'],worstPhase=worst['phase'],
               lowestLumaPhase=min(out['samples'],key=lambda r:r['luma'])['phase'])
    return out

def package(p,engine="both"):
    """Ship runtime files only. Workstation notes and prompts belong in the separate project."""
    from . import surface_export
    from studio import pack
    p=validate(p)
    d=ready(p)
    hero=p['actor'];w=p['world']
    require(engine in ('godot','unity','both'),"引擎类型无效")
    files=world_export.build_files(w,paint.build(w),engine)
    if d['surface']:
        extras=surface_export.build_files(hero,engine)
        sub,kind="MotionWeaveSurface","Mesh"
    else:
        _,rects,atlas,_=pack.pack_atlas(hero)
        data=dumps(pack.portable(hero,rects))
        extras={}
        if engine!='unity':extras.update({"Godot/"+k:v for k,v in pack.godot_export(hero,data,atlas).items()})
        if engine!='godot':extras.update({"Unity/"+k:v for k,v in pack.unity_export(hero,data,atlas).items()})
        sub,kind="MotionWeave","Rig"
    for path,value in extras.items():
        if path not in ("Godot/project.godot","Godot/Preview.tscn"):files[path]=value
    data={k:v for k,v in d.items() if k not in ('check','view')}
    data.update(mapName=w['name'],heroName=hero['name'],span=1 if d['surface'] else len(hero['parts']))
    files["route.json"]=dumps(data)
    files["navigation.json"]=dumps(d['check'])
    path=rig.ROOT/"engine2"
    if engine!='unity':
        files["Godot/MotionWeavePlay/route_demo.gd"]=(path/"route_demo.gd").read_bytes()
        files["Godot/Preview.tscn"]=f'''[gd_scene load_steps=4 format=3]

[ext_resource type="Script" path="res://MotionWeavePlay/route_demo.gd" id="1"]
[ext_resource type="PackedScene" path="res://MotionWeaveWorld/{w['name']}.tscn" id="2"]
[ext_resource type="PackedScene" path="res://{sub}/{hero['name']}.tscn" id="3"]

[node name="Playtest" type="Node2D"]
script = ExtResource("1")
settings = {dumps(dumps(data))}

[node name="World" parent="." instance=ExtResource("2")]

[node name="Actor" parent="." instance=ExtResource("3")]
'''
    if engine!='godot':
        dest="Unity/Assets/MotionWeavePlay/"
        files[dest+kind+"Playtest.json"]=dumps(data)
        fields={"__KIND__":kind,"__PERFORMER__":"MotionWeave.Surfaces.SurfacePlayer" if d["surface"] else "MotionWeave.MotionPlayer",
                "__BEGIN__":"actor.Initialize();" if d['surface'] else "actor.Play(settings.clip,settings.loop);",
                "__ACTOR_PATH__":"Assets/"+sub+("/Clips/" if d["surface"] else "/Rigs/"),"__EXT__":".mwsurf" if d["surface"] else ".mwrig"}
        for stem,folder in [("RouteDemo","Runtime"),("RouteBuilder","Editor")]:
            script=(path/(stem+".cs.in")).read_text(encoding="utf8")
            for key,value in fields.items():script=script.replace(key,value)
            files[dest+folder+"/"+kind+stem+".cs"]=script
    files["README.txt"]=(
        "织动 MotionWeave 3.1 · 关卡联调 / Playtest\n"
        "Godot 4 — 导入 Godot/project.godot，等待资源导入后按 F5。Run Preview.tscn.\n"
        "Unity — 在空白工程导入 Unity/Assets 下的目录，等待编译。启用 Physics 2D 和 Image Conversion 模块。\n"
        f"Choose Tools > MotionWeave > Create {kind} Playtest. Open only the newly saved scene and press Play.\n"
        "菜单命令会新建独立场景，已有未命名修改时请先自行保存。单独打开新场景，使用 1280 × 820 比例，再点播放。\n"
        "Space 播放或暂停 / play or pause. R 返回起点 / reset. WASD 按等距网格移动 / grid steps.\n"
        "角色使用固定片段，沿路线移动或按格切换。演示控制器不触发游戏事件，不包含游戏战斗逻辑。\n"
        "No source project, prompts or review notes. Keep your editable .mwlevel.json separately.\n")
    return world_export.zip_bytes(files)
