"""Export a scene as native engine assets, optionally with a portable visual review."""
import base64
import io
import struct
import zipfile
from studio.rig import ROOT, encode_png
from studio.pack import dumps
from . import scene,paint
from .scene import N,cell,project

def binary(b):
    return struct.pack("<I",len(b))+b

def zip_bytes(files):
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=4) as z:
        for path,body in sorted(files.items()):
            if not isinstance(path,str) or '\\' in path or path.startswith('/') or '..' in path.split('/'):
                raise ValueError('bad archive path')
            info=zipfile.ZipInfo(path,date_time=(2026,12,21,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,body)
    return stream.getvalue()


def world_data(s,assets):
    textures,pics=assets
    report=scene.audit(s)
    lookup={l["id"]:idx for idx,l in enumerate(s["layers"])}
    sprites=[]
    order=[]
    for idx,sp in enumerate(pics):
        sprites.append(dict(sp,group=lookup[sp["layer"]],order=idx*2))
        if sp["layer"]=="props" and not sp["id"].startswith('_'):
            order.append(dict(y=sp["base"],order=idx*2))
    def point(i,j):
        z=s["tiles"][cell(i,j)]["z"] if 0<=i<N and 0<=j<N else 0
        x,y=project(i,j,z)
        return dict(i=i,j=j,z=z,x=x,y=y)
    blocks=[point(*q) for q in report['blocked']]
    for i in range(N):
        blocks.extend([point(i,-1),point(i,N),point(-1,i),point(N,i)])
    start=next(x["order"] for x in sprites if x["id"]=="_shade")+1
    return dict(name=s["name"],layers=s["layers"],pictures=sprites,textures=list(textures),props=order,
                actorBase=start,path=report["path"],nodes=report["nodes"],blocks=blocks,
                route=[point(*xy) for xy in report["path"]],markers=[point(*s["spawn"]),point(*s["exit"])])


def gscene(s,d):
    root="res://MotionWeaveWorld/"
    folder=root+s["name"]+"/"
    tex={name:str(i+2) for i,name in enumerate(d["textures"])}
    intro={k:v for k,v in d.items() if k not in ('pictures','textures','blocks','markers')}
    lines=[f'[gd_scene load_steps={len(tex)+2} format=3]','',
           f'[ext_resource type="Script" path="{root}world_map.gd" id="1"]']
    for k,idx in tex.items():
        lines.append(f'[ext_resource type="Texture2D" path="{folder}{k}.png" id="{idx}"]')
    lines+=['',f'[node name="{s["name"]}" type="Node2D"]','script = ExtResource("1")',
            'map_json = '+dumps(dumps(intro))]
    for info in d['layers']:
        lines+=['',f'[node name="Layer_{info["id"]}" type="Node2D" parent="."]']
        if not info['visible']:lines.append('visible = false')
        for p in d["pictures"]:
            if p["layer"]!=info["id"]:continue
            lines+=['',f'[node name="Prop_{p["id"]}" type="Sprite2D" parent="Layer_{p["layer"]}"]',
                    f'position = Vector2({p["x"]}, {p["y"]})',f'z_index = {p["order"]}',
                    'centered = false',f'texture = ExtResource("{tex[p["key"]]}")',
                    f'scale = Vector2({p["sx"]:.8f}, {p["sy"]:.8f})',f'modulate = Color(1, 1, 1, {info["alpha"]})']
    lines+=['','[node name="Collision" type="StaticBody2D" parent="Layer_land"]']
    for index,pos in enumerate(d["blocks"]):
        lines+=['',f'[node name="Cell_{index}" type="CollisionPolygon2D" parent="Layer_land/Collision"]',
                f'position = Vector2({pos["x"]}, {pos["y"]})',
                'polygon = PackedVector2Array(0, -20, 40, 0, 0, 20, -40, 0)']
    for name,pos in zip(("Spawn","Exit"),d["markers"]):
        lines+=['',f'[node name="{name}" type="Marker2D" parent="Layer_land"]',f'position = Vector2({pos["x"]}, {pos["y"]})']
    return '\n'.join(lines)+'\n'


def build_files(s,assets,output="both"):
    s=scene.validate(s)
    d=world_data(s,assets)
    textures=assets[0]
    for p in d["pictures"]:
        im=textures[p["key"]]
        p.update(sx=p["w"]/im.width,sy=p["h"]/im.height)
    name=s["name"]
    files={}
    encoded={key:encode_png(tex) for key,tex in textures.items()}
    engine=ROOT/"engine2"
    if output in ("both","godot"):
        folder="Godot/MotionWeaveWorld/"
        for k,raw in encoded.items():
            files[folder+name+"/"+k+".png"]=raw
        files[folder+"world_map.gd"]=(engine/"world_map.gd").read_bytes()
        files[folder+name+".tscn"]=gscene(s,d)
        files["Godot/Preview.tscn"]=f'''[gd_scene load_steps=2 format=3]

[ext_resource type="PackedScene" path="res://MotionWeaveWorld/{name}.tscn" id="1_world"]

[node name="MapPreview" type="Node2D"]

[node name="{name}" parent="." instance=ExtResource("1_world")]
preview_pan = true
'''
        files["Godot/project.godot"]=f'''config_version=5

[application]
config/name="MotionWeave World · {name}"
run/main_scene="res://Preview.tscn"
config/features=PackedStringArray("4.5", "GL Compatibility")

[display]
window/size/viewport_width=1280
window/size/viewport_height=820
window/stretch/mode="canvas_items"

[rendering]
renderer/rendering_method="gl_compatibility"
environment/defaults/default_clear_color=Color(0.08,0.09,0.14,1)
'''
    if output in ("both","unity"):
        folder="Unity/Assets/MotionWeaveWorld/"
        unity_info={k:v for k,v in d.items() if k!='path'}
        files[folder+"Runtime/WorldMap.cs"]=(engine/"WorldMap.cs").read_bytes()
        files[folder+"Editor/WorldMapImporter.cs"]=(engine/"WorldMapImporter.cs").read_bytes()
        files[folder+"Maps/"+name+".mwmap"]=b'MWM2'+binary(dumps(unity_info).encode())+b''.join(binary(v) for v in encoded.values())
    return files


def package(s,engine="both"):
    s=scene.validate(s)
    assets=paint.build(s)
    files=build_files(s,assets,engine)
    files["Map.mwmap.json"]=dumps(s)
    files["navigation.json"]=dumps(scene.audit(s))
    files["preview.png"]=encode_png(paint.compose(s,assets))
    for i,layer in enumerate(s["layers"]):
        visible={**s,"layers":[dict(l,visible=True) for l in s["layers"]]}
        files[f'Layers/{i:02}_{layer["id"]}.png']=encode_png(paint.compose(visible,assets,only={layer["id"]}))
    files["README.txt"]=(ROOT/"engine2/world_notes.txt").read_bytes()
    return zip_bytes(files)


def preview(s):
    s=scene.validate(s)
    assets=paint.build(s)
    out=world_data(s,assets)
    out['art']={k:base64.b64encode(encode_png(v)).decode("ascii") for k,v in assets[0].items()}
    out['check']=scene.audit(s)
    return out
