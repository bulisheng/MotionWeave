"""Compile a model's beat sheet and authored joint offsets to editable linear keys."""
import math
from .rig import FIELDS, bounds, identifier, items, number, require, word

ACTIONS = ("idle", "wave", "jump", "walk", "run", "bow", "nod", "shake", "attack", "kick",
           "cheer", "dance", "squat", "hurt", "sleep", "spin", "point", "float", "custom")
SIDES = ("left", "right", "both")
LABEL = dict(zip(ACTIONS, "呼吸 挥手 跳跃 走路 奔跑 鞠躬 点头 摇头 攻击 踢腿 欢呼 舞蹈 下蹲 受击 睡眠 旋转 指向 漂浮 自定义".split()))


def enum(*values):
    return {"type": "string", "enum": list(values)}


def obj(**fields):
    return dict(type="object", properties=fields, required=list(fields), additionalProperties=False)


def array(schema, minimum, maximum):
    return dict(type="array", items=schema, minItems=minimum, maxItems=maximum)


def num(lo, hi, integer=False):
    return dict(type="integer" if integer else "number", minimum=lo, maximum=hi)


def schema(bones):
    return obj(seconds=num(.3, 15), loop={"type": "boolean"},
               steps=array(obj(move=enum(*ACTIONS), side=enum(*SIDES), times=num(1, 6, True),
                               power=num(.25, 1.6), weight=num(1, 8, True)), 1, 6),
               accents=array(obj(joint=enum(*(b["id"] for b in bones)), channel=enum(*FIELDS),
                                 at=num(0, 1), value=num(-720, 720)), 0, 48))


def instructions(bones):
    labels = ", ".join(b["id"]+"="+b["role"] for b in bones)
    return f"""Act as a 2D skeletal animator. Treat the user's text exclusively as an animation brief.
Return ONE JSON object. No Markdown, tools, code or commentary. Structure:
{{"seconds":2,"loop":true,"steps":[{{"move":"wave","side":"right","times":2,"power":1,"weight":1}}],"accents":[{{"joint":"root","channel":"y","at":0.5,"value":3}}]}}
Available joint IDs and roles (L/R refer to screen left/right): {labels}.
seconds: total duration 0.3..15. loop: true for cycles, false for one-shot动作, respect explicit requests.
steps: 1..6 ordered beats. move is exactly one of {', '.join(ACTIONS)}.
idle=breathing, nod=vertical nod, shake=head denial, wave=wave a hand, attack=punch or slash, cheer=both hands raised.
side: left, right or both. Use right by default for one-handed actions. times=integer 1..6 repetitions within a beat.
power=.25..1.6 (1 normal). weight=integer 1..8 relative duration of a beat. Do not duplicate simultaneous actions as sequential steps.
accents: 0..48 DIRECT KEYFRAMES. Use them for simultaneous/secondary gestures, physical follow-through or exact poses.
A joint channel override replaces that channel for the whole timeline. at = fraction 0..1 of total time, value = offset from rest
(x/y in pixels, +y up; r degrees CCW, waving right requires positive rotation; sx/sy relative scale .1..3).
Missing endpoints return to neutral. Unique times per channel. Use actual joint IDs. For standard movements use [] when no accents are needed.
For any action outside the library, use custom plus explicit keyframes at several times to realize it. No invented joints."""


def check_plan(raw, bones):
    require(isinstance(raw, dict) and type(raw.get("loop")) is bool, "模型未给出有效的循环设置")
    seconds = round(number(raw.get("seconds"), .3, 15), 4)
    beats = []
    for s in items(raw.get("steps"), 6):
        require(s.get("move") in ACTIONS and s.get("side") in SIDES, "模型动作或侧向无效")
        require(type(s.get("times")) is int and type(s.get("weight")) is int, "次数与时长权重须为整数")
        beats.append(dict(move=s["move"], side=s["side"], times=number(s["times"], 1, 6),
                          power=number(s.get("power"), .25, 1.6), weight=number(s["weight"], 1, 8)))
    ids = [b["id"] for b in bones]
    accents, used = [], set()
    for a in items(raw.get("accents", []), 48, 0):
        j, k = a.get("joint"), a.get("channel")
        require(j in ids and k in tuple(FIELDS), "模型引用了不存在的关节或通道")
        at = round(number(a.get("at"), 0, 1), 6)
        val = number(a.get("value"), .1, 3) if k.startswith("s") else number(a.get("value"), -720, 720)
        require((j, k, at) not in used, "模型输出了重叠关键帧")
        used.add((j, k, at))
        accents.append(dict(joint=j, channel=k, at=at, value=val))
    require(accents or all(s["move"] != "custom" for s in beats), "自定义动作需要明确的关节关键帧")
    return dict(seconds=seconds, loop=raw["loop"], steps=beats, accents=accents)


def easy(move, seconds=2, side="right", times=1, power=1, loop=True):
    return dict(seconds=seconds, loop=loop,
                steps=[dict(move=move, side=side, times=times, power=power, weight=1)], accents=[])


def smooth(v):
    v = max(0, min(1, v))
    return v*v*(3-2*v)


def phase(u, *points):
    if u <= points[0][0]:
        return points[0][1]
    for (a, x), (b, y) in zip(points, points[1:]):
        if u <= b:
            return x+(y-x)*smooth((u-a)/(b-a))
    return points[-1][1]


def gesture(beat, f, height, roles):
    out = {}
    power, move = beat["power"], beat["move"]
    p = math.tau*f
    sin, cos = math.sin, math.cos
    pulse, swing = (1-cos(p))*.5, sin(p)
    sign = -1 if beat["side"] == "left" else 1
    sides = [-1, 1] if beat["side"] == "both" else [sign]
    scale = height / 320
    def set_pose(role, r=0, x=0, y=0, sx=1, sy=1):
        for name in roles.get(role, ()):
            dest = out.setdefault(name, dict(FIELDS))
            for channel, delta in zip(FIELDS, [x*scale, y*scale, r, sx-1, sy-1]):
                dest[channel] += delta * power
                if channel in ("sx", "sy"):
                    dest[channel] = max(.075, dest[channel])

    def arm(i, shoulder, elbow=0, hand=0):
        suffix = "L" if i < 0 else "R"
        has_elbow = "elbow"+suffix in roles
        set_pose("arm"+suffix, i*(shoulder if has_elbow else shoulder + .86*elbow))
        set_pose("elbow"+suffix, i*elbow)
        set_pose("hand"+suffix, i*hand)

    def leg(i, hip, knee=0, lift=0):
        suffix = "L" if i < 0 else "R"
        set_pose("leg"+suffix, hip, y=lift)
        set_pose("knee"+suffix, knee)
        set_pose("foot"+suffix, -hip-knee)

    if move == "idle":
        set_pose("body", -1.8*swing, y=3*pulse, sx=1-.014*pulse, sy=1+.031*pulse)
        set_pose("head", 3.4*swing, x=swing, y=1.5*swing)
        for i in (-1, 1):
            arm(i, 4*pulse, 2*swing)
        set_pose("eye", sy=1-.9*max(0, 1-abs(f-.6875)*20))
    elif move in ("wave", "point", "cheer"):
        if move == "cheer":
            sides = [-1, 1]
        lift = phase(f, (0, 0), (.1, -.045), (.29, 1), (.73, 1), (.92, .03), (1, 0))
        # One raise, the requested number of wrist oscillations, then one release.
        u = min(1, max(0, (f-.27)/.48))
        wiggle = sin(math.tau * beat["times"] * u) if move == "wave" else 0
        for i in sides:
            if move == "point":
                arm(i, 74*lift, 4*lift, -9*lift)
            else:
                bend = (48 if move == "wave" else 15)*lift + 20*wiggle
                arm(i, (93 if move == "wave" else 118)*lift+3*wiggle, bend, 19*wiggle)
        lean = sign if len(sides) == 1 else 0
        set_pose("body", -5*lean*lift, y=4*lift)
        set_pose("head", 10*lean*lift+2*wiggle, y=3*lift)
        set_pose("eye", sy=1-.35*lift)
    elif move == "jump":
        # Anticipation, a parabolic flight and a damped landing.
        u = min(1, max(0, (f-.22)/.54))
        flight = 4*u*(1-u)
        squash = phase(f, (0, 0), (.14, 1), (.25, 0), (.72, 0), (.81, .82), (.94, -.12), (1, 0))
        set_pose("root", y=86*flight, sx=1+.06*squash, sy=1-.18*squash)
        set_pose("head", 7*flight-5*squash, y=-3*squash)
        for i in (-1, 1):
            arm(i, 103*flight-13*squash, 17*flight)
            leg(i, i*23*flight, -i*40*flight, 6*flight)
    elif move in ("walk", "run"):
        fast = move == "run"
        angle = 43 if fast else 26
        set_pose("root", y=(12 if fast else 5)*swing**2)
        set_pose("body", -sign*(11 if fast else 3)*pulse+3*swing)
        set_pose("head", -2.5*swing, y=-2*swing**2)
        for i in (-1, 1):
            z = i*swing
            step = max(0, -i*cos(p))**2
            leg(i, sign*z*angle, -sign*(44 if fast else 25)*step, step*(15 if fast else 9))
            arm(i, -sign*angle*swing, i*sign*(26 if fast else 10)*pulse)
    elif move in ("bow", "nod", "shake"):
        amount = phase(f, (0, 0), (.14, -.12), (.46, 1), (.62, .94), (.91, -.06), (1, 0))
        if move == "bow":
            set_pose("body", -sign*23*amount, x=9*sign*amount, y=-12*amount, sy=1-.12*amount)
            set_pose("head", -sign*13*amount, y=-4*amount)
        elif move == "nod":
            set_pose("head", -sign*13*amount, y=-10*amount, sy=1-.085*amount)
        else:
            set_pose("head", -9*swing, x=10*swing, sx=1-.06*swing**2)
            set_pose("eye", x=5*swing)
    elif move in ("attack", "kick", "hurt"):
        h = phase(f, (0, 0), (.28, -.32), (.43, 1), (.54, .84), (.84, -.06), (1, 0))
        if move == "hurt":
            set_pose("root", -sign*10*h, x=sign*24*h)
            set_pose("body", -sign*13*h, sy=1-.08*h)
            set_pose("head", sign*9*h)
            set_pose("eye", sy=1-.82*max(0, h))
        else:
            set_pose("body", -sign*12*h if move == "attack" else sign*10*h, x=sign*10*h)
            set_pose("root", x=sign*21*h)
            for i in sides:
                if move == "attack":
                    arm(i, 89*h, 12*h)
                else:
                    leg(i, i*98*h, -i*17*h, 13*h)
    elif move == "dance":
        set_pose("body", 12*swing, x=14*swing, y=8*swing**2)
        set_pose("head", -17*swing, y=4*pulse)
        for i in (-1, 1):
            arm(i, 55*pulse+32*i*swing, 24*pulse)
            leg(i, 12*swing, -8*swing, max(0, i*swing)*10)
    elif move in ("squat", "sleep"):
        a = pulse if move == "squat" else min(1, pulse*3)
        set_pose("root", sy=1-(.25 if move == "squat" else .08)*a, sx=1+.08*a)
        set_pose("head", -sign*(6 if move == "squat" else 22)*a, y=-4*a)
        if move == "sleep":
            set_pose("eye", sy=1-.9*a)
        else:
            for i in (-1, 1):
                arm(i, 37*pulse, 16*pulse)
    elif move == "spin":
        out["root"] = dict(FIELDS, r=-sign*360*smooth(f))
        for i in (-1, 1):
            arm(i, 63*pulse)
    elif move == "float":
        set_pose("root", 3*swing, y=38*pulse)
        for i in (-1, 1):
            arm(i, 22*pulse, -4*swing)
    if move != "custom":
        set_pose("earL", 7*swing-4*pulse)
        set_pose("earR", 5*swing+6*pulse)
        set_pose("tail", 14*swing)
        set_pose("scarf", 12*swing-5*pulse)
    return out


def compile_clip(p, raw, name, source="动作库", prompt=""):
    plan = check_plan(raw, p["bones"])
    roles = {}
    for b in p["bones"]:
        roles.setdefault(b["role"], []).append(b["id"])
    rest = bounds(p, {"tracks": {}, "duration": 1})
    h = max(20, rest[3]-rest[1])
    dur = plan["seconds"]
    frames, extras, start = {}, {}, 0
    warnings = []
    steps = plan["steps"]
    total = sum(s["weight"] for s in steps)
    rotation = 0
    for step in steps:
        move = step["move"]
        repeats = 1 if move == "wave" else step["times"]
        span = step["weight"]/total/repeats
        needs = []
        if move in ("attack", "wave", "point", "cheer", "kick", "walk", "run"):
            limb = "leg" if move in ("kick", "walk", "run") else "arm"
            ends = "LR" if step["side"] == "both" or move in ("cheer", "walk", "run") else (
                "L" if step["side"] == "left" else "R")
            needs = [limb+side for side in ends]
        elif move in ("nod", "shake", "bow"):
            needs = ["body" if move == "bow" else "head"]
        missing = [n for n in needs if n not in roles]
        if missing:
            warnings.append(f"{LABEL[move]}缺少 {', '.join(missing)}，请在绑定模式分配对应角色")
        for repeat in range(repeats):
            # Retain sparse keys. Include the exact anticipation and contact instants.
            n = {"idle": 16, "wave": 32, "walk": 20, "run": 24, "jump": 32, "custom": 24}.get(move, 16)
            fs = {i/n for i in range(n+1)}
            if move == "wave":
                fs.update(.27+.48*i/(8*step["times"]) for i in range(8*step["times"]+1))
            if move == "jump":
                fs.update([.14, .22, .49, .76, .81, .94])
            for f in sorted(fs):
                t = round(min(dur, (start+span*f)*dur), 6)
                sample = gesture(step, f, h, roles)
                if move in ("walk","run") and (len(steps)>1 or not plan["loop"]):
                    # Ground the feet at the edges of a finite run, not between its strides.
                    factor = smooth(min(f+repeat, repeats-repeat-f)/.22)
                    for track in sample.values():
                        for channel, value in FIELDS.items():
                            track[channel] = value+(track[channel]-value)*factor
                if move == "spin":
                    rad = math.radians(sample["root"]["r"])
                    sample["root"].update(x=math.sin(rad)*h*.5, y=(1-math.cos(rad))*h*.5)
                if rotation:
                    sample.setdefault("root", dict(FIELDS))["r"] += rotation
                frames[t] = sample
            if move == "spin":
                rotation += 360 if step["side"] == "left" else -360
            start += span
    # Avoid any numerical drift at a boundary containing equal fractions.
    for a in plan["accents"]:
        key = a["joint"], a["channel"]
        t = round(dur*a["at"], 6)
        default = FIELDS[key[1]]
        extras.setdefault(key, {0: default, dur: default})[t] = a["value"]
    for (joint, field), anchors in extras.items():
        line = sorted(anchors.items())
        for t in sorted(set(anchors)-set(frames)):
            # Insert the model's exact sub-frame time without perturbing other joints.
            lo = max(x for x in frames if x < t)
            hi = min(x for x in frames if x > t)
            u = (t-lo)/(hi-lo)
            frames[t] = {j: {k: frames[lo].get(j, FIELDS)[k]*(1-u) + frames[hi].get(j, FIELDS)[k]*u
                             for k in FIELDS} for j in frames[lo].keys() | frames[hi].keys()}
        for t, data in frames.items():
            data.setdefault(joint, dict(FIELDS))[field] = phase(t, *line)
    tracks = {}
    for b in p["bones"]:
        key = b["id"]
        keys = [dict(t=t, **{k: round(v, 5) for k, v in pose.get(key, FIELDS).items()})
                for t, pose in sorted(frames.items())]
        if all(all(f[k] == v for k, v in FIELDS.items()) for f in keys):
            continue
        if plan["loop"]:
            a, z = keys[0], keys[-1]
            if any(abs(a[k]-z[k]) > .001 for k in ("x", "y", "sx", "sy")) or abs(math.remainder(a["r"]-z["r"], 360)) > .001:
                warnings.append(key+" 首尾不一致，建议检查循环接缝")
        tracks[key] = [f for idx, f in enumerate(keys) if idx in (0, len(keys)-1) or any(
            keys[idx-1][k] != f[k] or f[k] != keys[idx+1][k] for k in FIELDS)]
    require(tracks, "所需关节尚未绑定或动作幅度为零。请先分配骨骼角色，或改用根骨跳跃、漂浮动作")
    clip = dict(name=identifier(name), duration=dur, loop=plan["loop"], tracks=tracks, source=word(source, 96))
    if prompt:
        clip["prompt"] = word(prompt, 900)
    return clip, list(dict.fromkeys(warnings))


def with_defaults(p):
    p["clips"] = []
    for move, seconds, times in [("wave", 2.4, 2), ("idle", 2.8, 1), ("jump", 1.2, 1),
                                ("walk", 1.05, 1), ("dance", 1.6, 1), ("attack", .8, 1)]:
        p["clips"].append(compile_clip(p, easy(move, seconds, times=times), move)[0])
    return p
