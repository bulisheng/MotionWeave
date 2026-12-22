"""Project boundary and affine animation math. Rig space is Y up, angles in degrees."""
import base64
import io
import math
import re
from pathlib import Path

from PIL import Image, UnidentifiedImageError

ROOT = Path(__file__).resolve().parents[1]
FORMAT = "motionweave-1"
FIELDS = {"x": 0, "y": 0, "r": 0, "sx": 1, "sy": 1}
MAX_PIXELS = 12_000_000
MAX_PARTS = 80
ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,47}")
DEVICE = re.compile(r"(?i:con|prn|aux|nul|com\d|lpt\d)")
ROLES = ("root", "body", "head", "eye", "earL", "earR", "scarf", "armL", "armR",
         "elbowL", "elbowR", "handL", "handR", "legL", "legR", "kneeL", "kneeR",
         "footL", "footR", "tail", "prop", "other")


class InputError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise InputError(message)


def number(x, low=-8192, high=8192):
    require(type(x) in (int, float) and low <= x <= high, f"数值应在 {low} 到 {high} 之间")
    return x


def word(s, n=64):
    require(isinstance(s, str) and 0 < len(s.strip()) <= n and s.isprintable(), "名称为空、过长或含控制字符")
    return s.strip()


def identifier(s):
    require(isinstance(s, str) and ID.fullmatch(s) and not DEVICE.fullmatch(s)
            and s not in ('constructor','toString','valueOf','hasOwnProperty','isPrototypeOf','toLocaleString','propertyIsEnumerable'),
            "标识以英文字母开头，可含数字、- 和 _，最多 48 字符，不能使用 Windows 保留文件名")
    return s


def items(x, limit, minimum=1):
    require(isinstance(x, list) and minimum <= len(x) <= limit and all(isinstance(i, dict) for i in x),
            f"预期 {minimum} 到 {limit} 条记录")
    return x


def encode_png(im):
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def b64(im):
    return base64.b64encode(encode_png(im)).decode("ascii")


def decode_image(encoded, png_only=True):
    require(isinstance(encoded, str) and 0 < len(encoded) < 24_000_000, "图像数据过大或缺失")
    try:
        data = base64.b64decode(encoded, validate=True)
        with Image.open(io.BytesIO(data), formats=["PNG"] if png_only else ["PNG", "JPEG", "WEBP"]) as src:
            require(src.width * src.height <= MAX_PIXELS and max(src.size) <= 4096, "单图上限 4096 边长、1200 万像素")
            require(not getattr(src, "is_animated", False), "请选择单帧图片")
            return src.convert("RGBA")
    except (ValueError, UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        if isinstance(exc, InputError):
            raise
        raise InputError("无法解码图像，请检查文件是否完整") from exc


def transform(row):
    return {k: number(row.get(k, default), 0.02, 10) if k.startswith("s")
            else number(row.get(k, default)) for k, default in FIELDS.items()}


def validate(p, check_images=True):
    """Rebuild from allowed fields so no untrusted object is ever used as a path or code."""
    require(isinstance(p, dict) and p.get("format") == FORMAT, "请选择 MotionWeave 1 工程")
    out = dict(format=FORMAT, name=identifier(p.get("name")), title=word(p.get("title")),
               bones=[], parts=[], clips=[])
    names, parts, clips = set(), set(), set()
    for b in items(p.get("bones"), MAX_PARTS + 1):
        key = identifier(b.get("id"))
        parent = b.get("parent", "")
        require(isinstance(parent, str) and ((key == "root" and not names and not parent)
                or (key != "root" and parent in names)), "根必须为 root，父骨须排在子骨之前")
        require(key not in names, "骨骼重名")
        role = b.get("role", key if key in ROLES else "other")
        require(role in ROLES and ((key == "root") == (role == "root")), "骨骼角色无效")
        names.add(key)
        out["bones"].append(dict(id=key, parent=parent, role=role, label=word(b.get("label", key)),
                                 **transform(b)))
    pixels = 0
    for part in items(p.get("parts"), MAX_PARTS):
        key = identifier(part.get("id"))
        require(key.lower() not in parts, "图层重名")
        parts.add(key.lower())
        bone = part.get("bone")
        require(isinstance(bone, str) and bone in names, "图层引用了不存在的骨骼")
        if check_images:
            im = decode_image(part.get("image"))
            require(max(im.size) <= 2048 and im.getbbox(), "图层最长边限 2048 且不可全透明")
            pixels += im.width * im.height
            require(pixels <= MAX_PIXELS, "图层总面积超过 1200 万像素")
        out["parts"].append(dict(id=key, bone=bone, x=number(part.get("x", 0)), y=number(part.get("y", 0)),
                                r=number(part.get("r", 0)), w=number(part.get("w"), 0.1, 4096),
                                h=number(part.get("h"), 0.1, 4096), image=part["image"]))
    total = 0
    for clip in items(p.get("clips"), 48):
        name = identifier(clip.get("name"))
        require(name.lower() not in clips, "动画重名")
        clips.add(name.lower())
        dur = number(clip.get("duration"), 0.1, 60)
        require(isinstance(clip.get("loop"), bool) and isinstance(clip.get("tracks"), dict), "动画轨道格式错误")
        c = dict(name=name, duration=dur, loop=clip["loop"], tracks={},
                 source=word(clip.get("source", "手动"), 96))
        if "prompt" in clip:
            c["prompt"] = word(clip["prompt"], 900)
        for key, values in clip["tracks"].items():
            require(key in names, "轨道引用了不存在的骨骼")
            last = -1
            result = []
            for frame in items(values, 2000):
                t = number(frame.get("t"), 0, dur)
                require(t > last, "关键帧必须按时间升序，且不能重叠")
                last = t
                result.append(dict(t=t, **transform(frame)))
            total += len(result)
            require(total <= 100_000, "工程关键帧过多，请拆分工程")
            c["tracks"][key] = result
        out["clips"].append(c)
    if p.get('brief'):
        from artroom import brief,drawing
        out["brief"]=brief.validate(p["brief"])
        if "boundMember" in p:out["boundMember"]=identifier(p["boundMember"])
        if p.get("drawing"):
            out["drawing"]=drawing.sanitize(p["drawing"],True)
            out["artTag"]=brief.art_tag(word(p.get("artTag","pending"),64),out["parts"],out["bones"])
            if p.get("proofGround") in ("dark","light"):out["proofGround"]=p["proofGround"]
    return out


def sample(frames, t):
    if not frames:
        return FIELDS
    if t <= frames[0]["t"]:
        return frames[0]
    for a, b in zip(frames, frames[1:]):
        if t <= b["t"]:
            u = (t - a["t"]) / (b["t"] - a["t"])
            return {k: a.get(k, v) * (1-u) + b.get(k, v) * u for k, v in FIELDS.items()}
    return frames[-1]


def affine(x=0, y=0, r=0, sx=1, sy=1):
    c, s = math.cos(math.radians(r)), math.sin(math.radians(r))
    return c*sx, s*sx, -s*sy, c*sy, x, y


def compose(a, b):
    i, j, k, l, x, y = a
    u, v, w, z, dx, dy = b
    return (i*u+k*v, j*u+l*v, i*w+k*z, j*w+l*z, i*dx+k*dy+x, j*dx+l*dy+y)


def pose(p, clip, t):
    world = {"": affine()}
    for b in p["bones"]:
        delta = sample(clip["tracks"].get(b["id"]), t)
        values = {k: b.get(k, v)*delta.get(k, v) if k.startswith("s") else b.get(k, v)+delta.get(k, v)
                  for k, v in FIELDS.items()}
        world[b["id"]] = compose(world[b["parent"]], affine(**values))
    return world


def bounds(p, clip=None):
    clips = [clip] if clip else p["clips"]
    left = bottom = math.inf
    right = top = -math.inf
    for c in clips:
        times = {0, c["duration"]}
        times.update(f["t"] for keys in c["tracks"].values() for f in keys)
        if len(times) > 240:
            times = {c["duration"]*i/240 for i in range(241)}
        for t in times:
            w = pose(p, c, t)
            for part in p["parts"]:
                a, b, h, d, x, y = compose(w[part["bone"]], affine(part["x"], part["y"], part["r"]))
                dx = (abs(a)*part["w"] + abs(h)*part["h"])*.5
                dy = (abs(b)*part["w"] + abs(d)*part["h"])*.5
                left, bottom, right, top = min(left, x-dx), min(bottom, y-dy), max(right, x+dx), max(top, y+dy)
    require(all(math.isfinite(i) and abs(i) < 100000 for i in (left, bottom, right, top)), "动画超出可用范围")
    return [round(i, 4) for i in (left, bottom, right, top)]
