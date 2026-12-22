"""Deterministic export to the documented Spine 4.2 JSON subset and two native players."""
import io
import json
import struct
import zipfile

from PIL import Image, ImageFilter
import numpy as np

from .rig import ROOT, FIELDS, bounds, decode_image, encode_png, validate, require


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def extend_edge_colors(image):
    """Keep alpha untouched. Give invisible neighbors a suitable color for straight-alpha bilinear sampling."""
    rgba = np.array(image)
    alpha = image.getchannel("A")
    edge = (rgba[:,:,3]==0) & (np.asarray(alpha.filter(ImageFilter.MaxFilter(3)))>0)
    y,x = np.nonzero(edge)
    h,w = edge.shape
    for start in range(0,len(y),65536):
        ys,xs=y[start:start+65536],x[start:start+65536]
        color = np.zeros((len(ys),3),dtype=np.int32)
        count = np.zeros((len(ys),1),dtype=np.int32)
        for dy in (-1,0,1):
            for dx in (-1,0,1):
                if not (dx or dy):
                    continue
                src = rgba[(ys+dy).clip(0,h-1),(xs+dx).clip(0,w-1)]
                visible = src[:,3:4]>0
                count += visible
                color += src[:,:3]*visible
        rgba[ys,xs,:3]=color//np.maximum(count,1)
    return Image.fromarray(rgba)


def pack_atlas(p):
    images = {part["id"]: decode_image(part["image"]) for part in p["parts"]}
    ordered = sorted(images.items(), key=lambda t: -t[1].height)
    options = []
    for max_width in (256, 512, 1024, 2048, 4096):
        if any(img.width+4 > max_width for _, img in ordered):
            continue
        rects = {}
        x = y = row_height = occupied = 0
        for key, img in ordered:
            w, h = img.size
            if x+w+4 > max_width:
                x = 0
                y += row_height
                row_height = 0
            rects[key] = (x+2, y+2, w, h)
            row_height = max(row_height, h+4)
            x += w+4
            occupied = max(x, occupied)
        if y+row_height <= 4096:
            options.append((occupied, y+row_height, rects))
    require(options, "图集放不进 4096 × 4096，请缩小图层")
    width, height, rects = min(options, key=lambda q: q[0]*q[1] + .08*max(q[0], q[1])**2)
    atlas = Image.new("RGBA", (width, height))
    for key, im in images.items():
        x, y, w, h = rects[key]
        im = extend_edge_colors(im)
        atlas.paste(im, (x, y))
        # Extrude a pixel for bilinear filtering. Keep one more transparent guard pixel.
        atlas.paste(im.crop((0, 0, w, 1)), (x, y-1))
        atlas.paste(im.crop((0, h-1, w, h)), (x, y+h))
        atlas.paste(im.crop((0, 0, 1, h)), (x-1, y))
        atlas.paste(im.crop((w-1, 0, w, h)), (x+w, y))
    lines = [p["name"]+".png", f"size: {width},{height}", "filter: Linear,Linear", "pma: false"]
    for key, (x, y, w, h) in rects.items():
        lines += [key, f"  bounds: {x},{y},{w},{h}", f"  offsets: 0,0,{w},{h}"]
    return images, rects, encode_png(atlas), "\n".join(lines)+"\n"


def spine_json(p):
    left, bottom, right, top = bounds(p, {"tracks": {}, "duration": 1})
    header = dict(spine="4.2.22", x=left, y=bottom, width=round(right-left, 4), height=round(top-bottom, 4),
                  images="./images/", fps=30)
    bones, slots, attachments, animations = [], [], {}, {}
    for b in p["bones"]:
        entry = dict(name=b["id"], x=b["x"], y=b["y"], rotation=b["r"], scaleX=b["sx"], scaleY=b["sy"])
        if b["parent"]:
            entry["parent"] = b["parent"]
        bones.append(entry)
    for part in p["parts"]:
        key = part["id"]
        slots.append(dict(name=key, bone=part["bone"], attachment=key))
        attachments[key] = {key: dict(type="region", path=key, x=part["x"], y=part["y"], rotation=part["r"],
                                      width=part["w"], height=part["h"])}
    for clip in p["clips"]:
        timelines = {}
        for name, keys in clip["tracks"].items():
            entry = {}
            rows = list(keys)
            if rows[0]["t"] > 0:
                rows.insert(0, dict(rows[0], t=0))
            if rows[-1]["t"] < clip["duration"]:
                rows.append(dict(rows[-1], t=clip["duration"]))
            if any(k["r"] for k in rows):
                entry["rotate"] = [dict(time=k["t"], value=k["r"]) for k in rows]
            if any(k["x"] or k["y"] for k in rows):
                entry["translate"] = [dict(time=k["t"], x=k["x"], y=k["y"]) for k in rows]
            if any(k["sx"] != 1 or k["sy"] != 1 for k in rows):
                entry["scale"] = [dict(time=k["t"], x=k["sx"], y=k["sy"]) for k in rows]
            if entry:
                timelines[name] = entry
        if not timelines:
            timelines["root"] = {"rotate": [{"time": 0, "value": 0}, {"time": clip["duration"], "value": 0}]}
        animations[clip["name"]] = {"bones": timelines}
    return dict(skeleton=header, bones=bones, slots=slots, skins=[dict(name="default", attachments=attachments)],
                animations=animations)


def portable(p, rects):
    idx = {b["id"]: i for i, b in enumerate(p["bones"])}
    bones = [dict(id=b["id"], parent=idx.get(b["parent"], -1), **{k: b[k] for k in FIELDS}) for b in p["bones"]]
    parts = []
    for part in p["parts"]:
        x, y, w, h = rects[part["id"]]
        parts.append(dict(id=part["id"], bone=idx[part["bone"]], ax=x, ay=y, aw=w, ah=h,
                          **{k: part[k] for k in ("x", "y", "r", "w", "h")}))
    clips = [dict(name=c["name"], duration=c["duration"], loop=c["loop"],
                  tracks=[dict(bone=idx[j], keys_=keys) for j, keys in c["tracks"].items()]) for c in p["clips"]]
    return dict(bones=bones, parts=parts, clips=clips)


def godot_export(p, rig_json, png):
    name = p["name"]
    files = {}
    base = f"MotionWeave/{name}"
    files["MotionWeave/motion_player.gd"] = (ROOT/"adapters/godot/motion_player.gd").read_bytes()
    files[base+".png"] = png
    scene = f'''[gd_scene load_steps=3 format=3]

[ext_resource type="Script" path="res://MotionWeave/motion_player.gd" id="1_player"]
[ext_resource type="Texture2D" path="res://{base}.png" id="2_atlas"]

[node name="{name}" type="Node2D"]
script = ExtResource("1_player")
atlas = ExtResource("2_atlas")
rig_json = {dumps(rig_json)}
start_clip = "{p["clips"][0]["name"]}"
'''
    files[base+".tscn"] = scene
    l, b, r, t = bounds(p)
    size = min(800 / max(1, r-l), 550 / max(1, t-b))
    x, y = 480-(l+r)*size/2, 320+(b+t)*size/2
    files["Preview.tscn"] = f'''[gd_scene load_steps=2 format=3]

[ext_resource type="PackedScene" path="res://{base}.tscn" id="1"]

[node name="Preview" type="Node2D"]

[node name="{name}" parent="." instance=ExtResource("1")]
position = Vector2({x:.5f}, {y:.5f})
scale = Vector2({size:.6f}, {size:.6f})
'''
    ground = {"light":"#FAF7F0","dark":"#17222D"}.get(p.get("proofGround"))
    ground = ground or (p["brief"]["colors"][0] if p.get("drawing") else None)
    backdrop = ", ".join(f"{int(ground[i:i+2],16)/255:.6f}" for i in (1,3,5)) if ground else "0.07451, 0.08627, 0.12941"
    files["project.godot"] = f'''config_version=5
[application]
config/name="MotionWeave {name}"
run/main_scene="res://Preview.tscn"
config/features=PackedStringArray("4.5", "GL Compatibility")
[display]
window/size/viewport_width=960
window/size/viewport_height=640
window/stretch/mode="canvas_items"
[rendering]
renderer/rendering_method="gl_compatibility"
environment/defaults/default_clear_color=Color({backdrop}, 1)
'''
    return files


def unity_export(p, rig_json, png):
    base = "Assets/MotionWeave/"
    files = {}
    for filename in ("Runtime/MotionPlayer.cs", "Editor/MotionRigImporter.cs"):
        files[base+filename] = (ROOT/"adapters/unity"/filename).read_bytes()
    block = rig_json.encode("utf-8")
    files[base+"Rigs/"+p["name"]+".mwrig"] = b"MWR1"+struct.pack("<I", len(block))+block+png
    return files


def package(project, initial=None):
    p = validate(project)
    if initial:
        p["clips"].sort(key=lambda c: c["name"] != initial)
    images, rects, png, atlas = pack_atlas(p)
    rig_json = dumps(portable(p, rects))
    name = p["name"]
    spine = {name+".json": json.dumps(spine_json(p), ensure_ascii=False, indent=2),
             name+".png": png, name+".atlas": atlas}
    for key, image in images.items():
        spine["images/"+key+".png"] = encode_png(image)
    files = {"Spine42": spine, "Godot": godot_export(p, rig_json, png), "Unity": unity_export(p, rig_json, png)}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
        def put(path, content):
            entry = zipfile.ZipInfo(path, date_time=(2026, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(entry, content)
        for parent, group in files.items():
            for path, content in group.items():
                put(parent+"/"+path, content)
        put("README.txt", (ROOT/"adapters/README.txt").read_bytes())
        put("playback.json", dumps([dict(name=c["name"], duration=c["duration"], loop=c["loop"]) for c in p["clips"]]))
    return buf.getvalue()
