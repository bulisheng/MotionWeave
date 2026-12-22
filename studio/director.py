"""AI design, direct joint animation, multi-action direction and vision operations."""
import json
from .characters import courier, design_schema, DESIGN_PROMPT, TITLES
from .importers import split_mask, VISION, vision_schema
from .models import infer
from .motion import schema, obj, array, enum, num, instructions, compile_clip, check_plan, LABEL
from .rig import decode_image, encode_png, identifier, items, number, validate, require, transform, word, FIELDS, bounds


def authored_schema(bones):
    key = obj(at=num(0,1), x=num(-1000,1000), y=num(-1000,1000), r=num(-720,720),
              sx=num(.1,3), sy=num(.1,3))
    return obj(seconds=num(.3,15), loop={"type":"boolean"},
               tracks=array(obj(joint=enum(*(b["id"] for b in bones)), keys=array(key,2,20)),1,20))


def authored_prompt(p):
    data = [{k:b[k] for k in ("id","role","parent","x","y","r")} for b in p["bones"]]
    return """You are the key animator of a 2D cutout character. Author the actual keyframes.
Output ONE JSON object following the schema. No Markdown, tools, scripts or files.
Time at is normalized to 0..1. seconds is total animation length. Each track must start at 0 and end at 1,
with strictly increasing times. Use sparse expressive poses with anticipation, follow-through and settling.
All values are local OFFSETS from setup. +x right, +y up, r in counterclockwise degrees. sx/sy are multipliers.
Neutral is x=0,y=0,r=0,sx=1,sy=1. For loops, match start and end. Omit unchanged joints.
Screen-right arm moves up with positive r, left with negative r. Use 2 to 5 important tracks and 4-7 keys each.
Do not move the root unless required by the brief. Do not repeat joint tracks. No invented ID.
Rig setup (pixels, parent relative): """ + json.dumps(data, separators=(",",":")) + """
JSON structure {"seconds":2,"loop":true,"tracks":[{"joint":"root","keys":[{"at":0,"x":0,"y":0,"r":0,"sx":1,"sy":1},{"at":1,"x":0,"y":0,"r":0,"sx":1,"sy":1}]}]}"""


def authored(p, raw, name, prompt, source):
    require(type(raw.get("loop")) is bool, "请重试，缺少循环设置")
    duration = round(number(raw.get("seconds"),.3,15),4)
    tracks, warnings = {}, []
    for row in items(raw.get("tracks"),20):
        joint = identifier(row.get("joint"))
        require(joint not in tracks and any(b["id"]==joint for b in p["bones"]), "生成的骨骼重复或不存在")
        frames = []
        for key in items(row.get("keys"),20,2):
            t = round(duration * number(key["at"],0,1),6)
            require(not frames or frames[-1]["t"] < t, "模型输出关键帧时间重叠，请重试")
            frames.append(dict(t=t,**transform(key)))
        require(frames[0]["t"]==0 and frames[-1]["t"]==duration, "模型关键帧未覆盖完整片段")
        if raw["loop"] and any(abs(frames[0][k]-frames[-1][k])>.001 for k in FIELDS):
            warnings.append(joint+" 首尾不一致，请检查循环")
        tracks[joint] = frames
    require(any(any(a[k]!=b[k] for k in FIELDS) for keys in tracks.values() for a,b in zip(keys,keys[1:])),
            "模型给出了静止姿势，请明确动作后重试")
    return dict(name=name, loop=raw["loop"], duration=duration, tracks=tracks, source=source, prompt=prompt), warnings


def generate(request):
    mode = request.get("mode")
    provider, model = request.get("provider"), request.get("model")
    prompt = word(" ".join(str(request.get("prompt","")).split()), 900)
    require(provider == "local" or request.get("confirmCloud") is True, "请确认使用云模型及可能产生的费用")
    if provider == "gemini":
        require(request.get("allowMetered") is True, "Gemini 默认不调用，请先在模型设置中确认本次会话允许按量计费")
    if mode == "illustrate":
        from . import vector
        require(provider!="local", "自由绘制需要支持长结构化输出的云端模型")
        spec,meta=infer(provider,model,vector.PROMPT,prompt,vector.schema())
        p,warnings=vector.create(spec,provider+" · "+meta["model"],prompt)
        return dict(project=p, info=meta, summary=f"{p['title']} · {len(p['parts'])} 个原创图层",warnings=warnings)
    if mode == "design":
        spec, meta = infer(provider, model, DESIGN_PROMPT, prompt, design_schema())
        return dict(project=courier(spec), info=meta, summary=spec["title"]+" · 已创建角色和基础动作", warnings=[])
    if mode == "vision":
        require(provider=="codex" and request.get("confirmImage") is True, "只有确认发送后才会将图片传给 Codex")
        im = decode_image(request.get("image"), False)
        im.thumbnail((1600,1600))
        require(im.getbbox(), "图片完全透明")
        raw, meta = infer(provider, model, VISION, prompt, vision_schema(), encode_png(im))
        p, fraction = split_mask(im, raw)
        return dict(project=p, info=meta, summary=f"切分出 {len(p['parts'])} 层 · 多边形覆盖 {fraction:.1%}",
                    warnings=["仅拆分可见像素，未补绘遮挡部位。请检查轴心、接缝和层序"])
    require(mode in ("motion","keys"), "不支持的生成类型")
    p = validate(request["project"])
    name = identifier(request["name"])
    require(name.lower() not in [c["name"].lower() for c in p["clips"]], "请使用未占用的动画名")
    require(len(p["clips"]) < 48, "已达到 48 段动画上限")
    direct = mode=="keys"
    system = authored_prompt(p) if direct else instructions(p["bones"])
    shape = authored_schema(p["bones"]) if direct else schema(p["bones"])
    raw, meta = infer(provider, model, system, prompt, shape)
    source = provider + " · " + meta["model"]
    if direct:
        clip, warnings = authored(p, raw, name, prompt, source)
        summary = f"原创 {len(clip['tracks'])} 条关节轨道"
    else:
        plan = check_plan(raw, p["bones"])
        clip, warnings = compile_clip(p, plan, name, source, prompt)
        summary = " → ".join(LABEL[s["move"]]+(f" ×{s['times']}" if s["times"]>1 else "") for s in plan["steps"])
    p["clips"].append(clip)
    checked = validate(p, check_images=False)
    bounds(checked, clip)
    return dict(clip=checked["clips"][-1], info=meta, summary=summary, warnings=warnings)
