"""Package sampled vertex animation in two independently executable engine formats."""
import base64
import numpy as np
from PIL import Image
from .mesh import validate, sample, as_image, render, rig_texture, viewport
from .world_export import binary, zip_bytes
from studio.rig import require,decode_image,ROOT,encode_png
from studio.pack import dumps


def data(p):
    c=p["clip"]
    # Ordered union supports alternate attachments at constant draw order.
    draws=[]
    for f in c["frames"]:
        previous=-1
        for q in f["visible"]:
            k=q["key"]
            if k not in draws:draws.insert(previous+1,k)
            pos=draws.index(k)
            require(pos>previous,"该片段存在动态换序，暂不能作为固定网格导出")
            previous=pos
    require(sum(len(c["keys"][k]["uv"])//2 for k in draws)<65535,"顶点数超出单网格范围")
    parts=[dict(uv=[round(u,8) for u in c["keys"][k]["uv"]],tris=c["keys"][k]["tris"],
                add=c["keys"][k]["blend"].lower()=="additive") for k in draws]
    view=viewport([c],512,512)
    _,_,cx,cy,scale=view
    first={q["key"]:q for f in c["frames"] for q in f["visible"]}
    frames=[]
    for ratio,f in zip(c['times'],c['frames']):
        values={v["key"]:v for v in f['visible']}
        coords=[];colors=[]
        for k in draws:
            slot=values.get(k,first[k])
            pos=slot['vertices']
            coords.extend(round((v-(cy if i%2 else cx))*scale,4) for i,v in enumerate(pos))
            colors.extend([round(v,6) for v in slot["rgba"]] if k in values else [0]*4)
        frames.append(dict(t=round(ratio*c["duration"],7),xy=coords,rgba=colors))
    return dict(parts=parts,frames=frames,duration=c["duration"],loop=p["loop"],events=c.get("events",[]))


def thumbnail(p,t=.35,size=512):
    c=p['clip']
    tex=rig_texture(decode_image(p['texture']),p['pma'])
    return as_image(render(c,sample(c,t),tex,viewport([c],size,size)),(20,24,35))


def build_files(p,engine="both"):
    p=validate(p)
    name=p['name']
    doc=dumps(data(p))
    img=decode_image(p["texture"])
    if not p["pma"]:
        rgba=np.array(img)
        rgba[:,:,:3]=np.rint(rgba[:,:,:3].astype(float)*rgba[:,:,3:4]/255).astype(np.uint8)
        img=Image.fromarray(rgba)
    png=encode_png(img)
    result={}
    src=ROOT/"engine2"
    if engine in ("both","unity"):
        path="Unity/Assets/MotionWeaveSurface/"
        result[path+"Runtime/SurfacePlayer.cs"]=(src/"SurfacePlayer.cs").read_bytes()
        result[path+"Editor/SurfaceImporter.cs"]=(src/"SurfaceImporter.cs").read_bytes()
        result[path+"Surface.shader"]=(src/"Surface.shader").read_bytes()
        result[path+"Clips/"+name+".mwsurf"]=b"MWS2"+binary(doc.encode("utf8"))+png
    if engine in ("both","godot"):
        path="Godot/MotionWeaveSurface/"
        for file in ("surface_player.gd","surface.gdshader"):result[path+file]=(src/file).read_bytes()
        raw_png=base64.b64encode(png).decode('ascii')
        result[path+name+".tscn"]=f'''[gd_scene load_steps=2 format=3]

[ext_resource type="Script" path="res://MotionWeaveSurface/surface_player.gd" id="1"]

[node name="{name}" type="Node2D"]
script = ExtResource("1")
atlas_png = "{raw_png}"
clip_json = {dumps(doc)}
'''
        result["Godot/Preview.tscn"]=f'''[gd_scene load_steps=2 format=3]

[ext_resource type="PackedScene" path="res://MotionWeaveSurface/{name}.tscn" id="1"]
[node name="Preview" type="Node2D"]
[node name="{name}" parent="." instance=ExtResource("1")]
position = Vector2(256,256)
'''
        result["Godot/project.godot"]=f'''config_version=5
[application]
config/name="MotionWeave Surface {name}"
run/main_scene="res://Preview.tscn"
config/features=PackedStringArray("4.5", "GL Compatibility")
[display]
window/size/viewport_width=512
window/size/viewport_height=512
window/stretch/mode="canvas_items"
[rendering]
renderer/rendering_method="gl_compatibility"
environment/defaults/default_clear_color=Color(0.078431,0.094118,0.137255,1)
'''
    return result


def package(p,engine="both"):
    out=build_files(p,engine)
    out["preview.png"]=encode_png(thumbnail(p))
    out["clip.mws.json"]=dumps(p)
    out["README.txt"]=("网格动画以采样姿势播放。Unity 复制 Assets/MotionWeaveSurface 后等待编译，使用 Clips 下的 .mwsurf，"+
                       "相机正交尺寸 2.56，居中。Godot 只复制 MotionWeaveSurface 到 res://，实例化同名场景。"+
                       "单独测试可导入 Godot/project.godot。资源为单页预乘透明纹理，保持原目录与 shader。"+
                       "保留事件名和时刻，使用 motion_event 或 MotionEvent 接收。").encode("utf8")
    return zip_bytes(out)
