"""Import aligned PNGs, visible PSD pixel layers and vision-derived cutouts."""
import base64
import io
import json
import re
import zipfile

from PIL import Image

from .characters import TITLES, bone, flat_image, part, project
from .motion import array, enum, num, obj, easy, compile_clip
from .rig import MAX_PARTS, MAX_PIXELS, ROLES, FIELDS, InputError, decode_image, encode_png, require, validate, identifier, number, items

PARENTS = {
    "head": "body", "eye": "head", "earL": "head", "earR": "head", "tail": "body", "scarf": "body",
    "armL": "body", "armR": "body", "elbowL": "armL", "elbowR": "armR", "handL": "elbowL", "handR": "elbowR",
    "kneeL": "legL", "kneeR": "legR", "footL": "kneeL", "footR": "kneeR", "prop": "handR"
}


def guess_role(label):
    text = re.sub("[^a-zA-Z\u4e00-\u9fff]", "", label).lower()
    for key in ROLES[1:-1]:
        if text == key.lower() or text == TITLES[key]:
            return key
    side = "L" if ("左" in text or text.startswith("left") or text.endswith(("left", "l")) or label.startswith("L_")) else "R"
    for pattern, role in [("forearm|elbow|下臂|小臂|肘", "elbow"), ("arm|肩膀|手臂|胳膊|上臂", "arm"),
                          ("手|hand|glove", "hand"), ("膝|小腿|shin|knee", "knee"), ("leg|腿|thigh", "leg"),
                          ("foot|shoe|boot|脚|鞋", "foot"), ("ear|耳", "ear")]:
        if re.search(pattern, text):
            return role+side
    for pattern, role in [("eye|眼", "eye"), ("head|face|头部|脑袋|脸|^头$", "head"), ("body|chest|torso|身|胸|躯干", "body"),
                          ("tail|尾巴", "tail"), ("scarf|围巾", "scarf"), ("weapon|sword|剑|道具", "prop")]:
        if re.search(pattern, text):
            return role
    return "other"


def assemble(layers, size, title):
    """Each layer is (name, role, image, left, top, optional absolute pivot) in painter order."""
    w, h = size
    require(0 < len(layers) <= MAX_PARTS, "未找到可见图层，或图层数超过 80")
    scale = min(1, 520/max(w,h))
    p = project("Cutout", title)
    bone(p, "root", "")
    records, by_role = [], {}
    joints = {"root":(w*.5,h)}
    for idx, (label, role, im, x, y, pivot) in enumerate(layers):
        require(role in ROLES[1:], "未知骨骼角色")
        key = role if role != "other" and role not in by_role else f"layer{idx+1}"
        by_role.setdefault(role, key)
        if not pivot:
            u, v = .5, .5
            if role.startswith(("arm", "elbow", "hand", "leg", "knee", "foot")):
                v = .18
            elif role in ("head", "body", "earL", "earR"):
                v = .82
            pivot = x+im.width*u, y+im.height*v
        joints[key] = pivot
        label = "".join(c for c in str(label) if c.isprintable()).strip()[:42] or key
        records.append((key, role, label, im, x, y))
    remaining = list(records)
    seen = {"root"}
    while remaining:
        before = len(remaining)
        for record in remaining[:]:
            key, role, label, im, x, y = record
            target = PARENTS.get(role, "root")
            while target not in by_role and target != "root":
                target = PARENTS.get(target, "root")
            parent = by_role.get(target, "root")
            if parent not in seen:
                continue
            dx, dy = joints[parent]
            ax, ay = joints[key]
            bone(p, key, parent, (ax-dx)*scale, (dy-ay)*scale, role=role, label=label)
            remaining.remove(record)
            seen.add(key)
        require(len(remaining) < before, "父子骨骼不能成环")
    for key, role, label, im, x, y in records:
        width, height = im.size
        ax, ay = joints[key]
        im.thumbnail((2048,2048), Image.Resampling.LANCZOS)
        part(p, key, key, im, (x+width*.5-ax)*scale, (ay-y-height*.5)*scale, w=width*scale, h=height*scale)
    if "body" in by_role or "head" in by_role:
        p["clips"].append(compile_clip(p, easy("idle", 2.5), "idle")[0])
    if "armR" in by_role or "armL" in by_role:
        p["clips"].append(compile_clip(p, easy("wave", side="right" if "armR" in by_role else "left"), "wave")[0])
    for key in ("jump", "float"):
        p["clips"].append(compile_clip(p, easy(key, 1.4 if key=="jump" else 3), key)[0])
    return validate(p)


def aligned(files):
    images = []
    used = 0
    for item in items(files, MAX_PARTS):
        label = str(item.get("name", "layer")).rsplit(".", 1)[0]
        im = decode_image(item.get("image"), False)
        if len(files) == 1:
            return flat_image(im)
        rect = im.getbbox()
        if rect:
            used += (rect[2]-rect[0])*(rect[3]-rect[1])
            require(used <= MAX_PIXELS, "PNG 图层总像素过多")
            images.append((label, im.size, im.crop(rect), rect))
    require(images, "请选择可见图片")
    w = max(s[0] for _, s, _, _ in images)
    h = max(s[1] for _, s, _, _ in images)
    layers = [(label, guess_role(label), im, box[0]+(w-s[0])*.5, box[1]+(h-s[1])*.5, None)
              for label, s, im, box in images]
    return assemble(layers, (w,h), "分层角色")


def psd(data):
    from psd_tools import PSDImage
    require(len(data) < 48_000_000 and data[:4] == b"8BPS", "PSD 无效或超过 48 MB")
    source = PSDImage.open(io.BytesIO(data))
    require(max(source.size) <= 4096 and source.width*source.height <= MAX_PIXELS, "请将画布缩小到 4096 以内")
    layers, used, skipped = [], 0, 0
    for layer in source.descendants():
        if layer.is_group() or not layer.is_visible() or layer.width < 1 or layer.height < 1:
            continue
        used += layer.width*layer.height
        require(used <= MAX_PIXELS*2 and len(layers) < MAX_PARTS, "可见图层过多或尺寸过大")
        image = layer.topil() if layer.has_pixels() else None
        if image is None:
            skipped += 1
            continue
        im = image.convert("RGBA")
        box = im.getbbox()
        if box:
            im = im.crop(box)
            if layer.opacity < 255:
                im.putalpha(im.getchannel("A").point(lambda a: a*layer.opacity//255))
            layers.append((layer.name, guess_role(layer.name), im, layer.left+box[0], layer.top+box[1], None))
    return assemble(layers, source.size, "PSD 分层角色"), skipped


def vision_schema():
    return obj(layers=array(obj(role=enum(*ROLES[1:]), px=num(0,1000,True), py=num(0,1000,True),
                                outline=array(obj(x=num(0,1000,True), y=num(0,1000,True)),3,24)), 1,20))


VISION = """Analyze the supplied isolated 2D sprite as a cutout animator. JSON only. No tools.
Split the VISIBLE subject into logical rigid parts for animation. Use non-overlapping polygons covering
all visible pixels as closely as possible. Report points normalized 0..1000: (0,0) top left, (1000,1000)
bottom right of the entire supplied image. px,py = pivot for that part, not the center, e.g. neck for head,
shoulder for arm and hip for leg. Screen left = L. Keep hair with head, boots with legs, fingers with arms.
For a humanoid use legL, legR, body, head, armL, armR in back to front drawing order.
Use 5..12 clockwise vertices per outline, allowing padding into the transparent background. Use unique roles.
No background polygon. Never produce code or text outside the JSON."""


def split_mask(im, plan):
    from .masks import register, visible_layers
    w, h = im.size
    records = []
    for rec in items(plan.get("layers"),20):
        role = rec.get("role")
        require(role in ROLES[1:], "模型给出未知图层")
        points = [(round(number(t.get("x"),0,1000)*w/1000), round(number(t.get("y"),0,1000)*h/1000))
                  for t in items(rec.get("outline"), 24,3)]
        pivot = number(rec.get("px"),0,1000)*w/1000, number(rec.get("py"),0,1000)*h/1000
        records.append((role,pivot,points))
    chunks, coverage = visible_layers(im, register(im, records))
    layers = [(TITLES[role], role, image,x,y,pivot) for role,image,x,y,pivot in chunks]
    return assemble(layers,im.size,"AI 分层角色"), coverage


def spine_zip(data):
    """Import the linear region subset. Never extract a ZIP entry to disk."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        files = z.infolist()
        require(len(files) < 600 and sum(f.file_size for f in files) <= 96_000_000, "ZIP 超出大小或文件数限制")
        require(len({f.filename.casefold() for f in files})==len(files), 'ZIP 中有重复名称')
        choices = [f for f in files if f.filename.lower().endswith(".json") and
                   ("/spine42/" in ("/"+f.filename.lower()) or "/" not in f.filename.strip("/")) and
                   f.filename.casefold() not in ("playback.json","delivery.json")]
        require(len(choices)==1 and choices[0].file_size <= 32_000_000, "ZIP 需包含一个 Spine42/ 或根目录下的 JSON")
        path = choices[0].filename
        s = json.loads(z.read(path).decode("utf-8-sig"))
        require(str(s["skeleton"].get("spine","")).startswith("4.2."), "仅支持 Spine 4.2 区域附件 JSON")
        require(not any(s.get(k) for k in ["ik","transform","path","physics","events"]) and len(s["skins"])==1,
                "此版本仅支持单皮肤、无约束的线性动画")
        p = project("Imported", "Spine 导入")
        prefix = path[:-len(path.split("/")[-1])]
        folder = s["skeleton"].get("images","images/").replace("\\","/").lstrip("./").rstrip("/")
        loops = {}
        if "playback.json" in z.namelist():
            loops = {v["name"]:v["loop"] for v in json.loads(z.read("playback.json"))}
        for b in items(s["bones"], MAX_PARTS+1):
            key = identifier(b["name"])
            require(not (b.get("shearX") or b.get("shearY")) and b.get("inherit","normal")=="normal",
                    "暂不支持切变或特殊继承方式")
            role = "root" if key=="root" else guess_role(key)
            bone(p, key, b.get("parent",""), b.get("x",0), b.get("y",0), b.get("rotation",0),role,key)
            p["bones"][-1].update(sx=b.get("scaleX",1),sy=b.get("scaleY",1))
        for slot in items(s["slots"], MAX_PARTS):
            key = identifier(slot["name"])
            group = s["skins"][0]["attachments"][key]
            require(len(group)==1 and slot.get("blend","normal")=="normal" and
                    slot.get("color","ffffffff").lower()=="ffffffff", "只支持单附件、白色、正常混合插槽")
            att = group[slot["attachment"]]
            require(att.get("type","region")=="region" and not att.get("sequence") and
                    att.get("color","ffffffff").lower()=="ffffffff", "目前仅支持普通区域附件")
            fn = att.get("path",att.get("name",slot["attachment"]))+".png"
            img_path = prefix+(folder+"/" if folder else "")+fn
            im = decode_image(base64.b64encode(z.read(img_path)).decode("ascii"))
            part(p,key,slot["bone"],im,att.get("x",0),att.get("y",0),att.get("rotation",0),
                 att.get("width",im.width)*att.get("scaleX",1),att.get("height",im.height)*att.get("scaleY",1))
        for name, anim in s["animations"].items():
            require(set(anim)<= {"bones"}, "不支持插槽曲线、事件或变形轨")
            tracks, duration = {}, 0
            for joint, channels in anim["bones"].items():
                require(set(channels)<= {"rotate","scale","translate"}, "不支持的轨道通道")
                times = sorted({number(k.get("time",0),0,60) for frames in channels.values() for k in items(frames,2000)})
                require(times and times[0]==0 and all(not k.get("curve") for frames in channels.values() for k in frames),
                        "需从 0 秒开始的线性关键帧")
                merged = [dict(FIELDS,t=t) for t in times]
                for field, frames in channels.items():
                    names = {"rotate":{"value":"r"},"scale":{"x":"sx","y":"sy"},"translate":{"x":"x","y":"y"}}[field]
                    require(frames[0].get("time",0) == 0 and all(a.get("time",0)<b.get("time",0) for a,b in zip(frames,frames[1:])),
                            "每条通道须由 0 秒开始并严格升序")
                    i=0
                    for key in merged:
                        while i+1<len(frames) and key["t"]>=frames[i+1].get("time",0):
                            i+=1
                        a, b = frames[i], frames[min(i+1,len(frames)-1)]
                        u = 0 if a is b else (key["t"]-a.get("time",0))/(b.get("time",0)-a.get("time",0))
                        for src,dst in names.items():
                            key[dst] = a.get(src,FIELDS[dst])*(1-u)+b.get(src,FIELDS[dst])*u
                duration = max(duration,times[-1])
                tracks[joint] = merged
            p["clips"].append(dict(name=name,duration=duration,loop=loops.get(name,True),tracks=tracks,source="Spine 4.2"))
        if not p["clips"]:
            p["clips"] = [dict(name="setup",duration=1,loop=True,tracks={},source="Spine 4.2")]
        return validate(p)
