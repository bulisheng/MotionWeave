"""Model-authored normalized motion channels, independent of any character or animation file."""
from studio.motion import array, obj, num, enum
from studio.rig import require,items,number

def schema(roles):
    key=obj(part=enum(*roles),axis=enum("x","y","turn","width","height"),values=array(num(-90,90),5,9))
    return obj(seconds=num(.5,6),channels=array(key,4,20))


DIRECTION="""Design a polished 2-D action using only semantic part names. No tools, no looking up references.
Return JSON with seconds (duration) and channels. Each channel chooses one part and one axis, with 5 or 9
evenly spaced signed values (at normalized times 0,0.25,0.5,0.75,1 or eighths). Unique part-axis pairs.
Offsets relative to neutral. x,y: percent of total silhouette height, y positive up. turn: degrees CCW.
width,height: percentage size delta (0 is rest, 3 means +3%). Bilateral roles apply symmetrically:
for mirrored pairs give values as seen on the right, and left rotation and horizontal motion will be negated.
Prefer purposeful layered secondary motion. Use 7-13 channels with overlapping timing per clip.
For idle loops first = last, natural moderate amplitude smoothly changing and readable.
For strikes include anticipation, quick impact and a soft release, start and finish neutral.
All poses are new, no access to existing animation data."""


def synthesize(plan,groups,extent,repeat=True,frames=65):
    samples=[i/(frames-1) for i in range(frames)]
    out={}
    used=set()
    seconds=number(plan["seconds"],.5,6)
    for channel in items(plan["channels"],20):
        role=channel["part"]
        axis=channel["axis"]
        require(role in groups and axis in ("x","y","turn","width","height"),"未知关节通道")
        require((role,axis) not in used,"重复的关节通道")
        used.add((role,axis))
        values=[number(v,-90,90) for v in channel["values"]]
        require(5<=len(values)<=9,"采样点不足")
        if repeat:
            values[-1]=values[0]
        def value(q):
            n=len(values)-1
            v=q*n
            k=int(v)
            t=v-k
            def point(i):
                return values[i%n] if repeat else values[min(n,max(i,0))]
            a,b,c,d=(point(k+j) for j in (-1,0,1,2))
            return b+.5*t*(c-a+t*(2*a-5*b+4*c-d+t*(3*(b-c)+d-a)))
        for joint,side,weight,lag in groups[role]:
            dst=out.setdefault(joint,{}).setdefault(axis,[0]*frames)
            for i,fraction in enumerate(samples):
                q=(fraction-lag)%1 if repeat else min(1,max(0,(fraction-lag)/(1-lag)))
                x=value(q)*weight*(side if axis in ("x","turn") else 1)
                if axis in ("x","y"):
                    x*=extent*.01
                if axis in ("width","height"):
                    x*=.01
                dst[i]+=round(x,5)
    return dict(seconds=seconds,loop=repeat,count=frames,tracks=out)


# Semantic labels are deliberately separate from source asset IDs.
ROLES={"core":"主体","torso":"胸腹","head":"头部","neck":"颈部","jaw":"下颌","ear":"双耳","eye":"眼睛",
       "wing":"翼根","wingTip":"翼尖","claw":"爪臂","clawBase":"臂根","clawElbow":"臂肘","clawTip":"末端爪",
       "leg":"大腿","knee":"膝盖","foot":"脚","tailBase":"尾根","tailMiddle":"尾中","tailTip":"尾尖",
       "turret":"炮台","cloud":"背云","prop":"道具","flare":"发光","hair":"发梢","cloth":"衣摆"}

def suggest(ids):
    import re
    guessed=[]
    for joint in ids:
        low=joint.lower()
        side=-1 if low.startswith('nearfin') or re.search(r"(^l[_-]|left|[_-]l($|[_0-9-])|左)",low) or joint.endswith("L") else 1
        if "tail" in low or "尾" in low:
            role="tailTip" if re.search(r"[4-9]|tip",low) else "tailMiddle" if re.search(r"[23]",low) else "tailBase"
        elif "wing" in low or "翼" in low:
            role="wingTip" if re.search(r"[23]|tip",low) else "wing"
        else:
            role=next((k for k,expr in [
                ("core","body_ctrl|^body$|^main$|^boss[0-9]*$|主体"),
                ("torso","torso|chest|spine|躯干"),("head","head|头"),("neck","neck|颈"),("jaw","jaw|嘴|颚"),
                ("wing","fin$|鳍"),("ear","^ear|_ear|耳"),("eye","eye|眼"),("claw","paw|claw|爪"),("clawBase","arm|手臂"),
                ("clawElbow","elbow|肘"),("clawTip","hand|手"),("leg","leg|腿"),("foot","foot|脚"),
                ("knee","knee|膝"),("cloud","cloud_root|云"),("turret","pao|turret|炮"),
                ("cloth","scarf|cloth|裙|衣摆"),("hair","hair|发梢"),("prop","prop|star|道具")
            ] if re.search(expr,low)),None)
        if role:
            guessed.append(dict(joint=joint,role=role,side=side,weight=.75,lag=.03 if role.endswith("Tip") else 0))
    if not any(q["role"]=="core" for q in guessed):
        guessed.insert(0,dict(joint=ids[0],role="core",side=1,weight=1,lag=0))
    return guessed


def groups(binding,ids):
    result={}
    used=set()
    for row in items(binding,192):
        key=row["joint"]
        require(key in ids and key not in used and row["role"] in ROLES and row["side"] in (-1,1),"绑定角色、方向或关节无效")
        used.add(key)
        result.setdefault(row["role"],[]).append((key,row["side"],number(row.get("weight",1),.05,2),number(row.get("lag",0),0,.4)))
    return result


def direct(p,brief,provider="local",model=None,loop=True,binding=None,plan=None):
    from studio.models import infer
    from . import spineio,mesh
    mesh.validate(p)
    require("setup" in p,"该网格仅含烘焙数据。先导入原始 JSON 图集 ZIP")
    rd=spineio.from_setup(p)
    binds=binding or p.get("binding") or suggest(rd.ids)
    lookup=groups(binds,rd.ids)
    role_list=list(lookup)
    if plan is None:
        directions=DIRECTION+"\nAvailable parts: "+", ".join(role_list)+(". Seamless loop." if loop else ". One shot.")
        if len(lookup)==1:directions+=" Only animate core in 4 or 5 different axes."
        if provider=="local":directions+=" Use exactly 5 values per channel and 5 to 7 channels. Do not repeat part-axis pairs."
        plan,meta=infer(provider,model,directions,brief,schema(role_list))
    else:meta=dict(provider='replay',model='recorded',elapsed=0)
    frame=rd.select('setup').frame(0)
    bounds=[d for v in frame["visible"] for d in v["vertices"][1::2]]
    require(bounds,"初始化姿势无可见附件")
    extent=max(bounds)-min(bounds)
    program=synthesize(plan,lookup,extent,loop,65)
    result=rd.bake('setup',loop,65,p["name"],program)
    result.update(binding=binds,title=(p["title"].split(" · ")[0][:36]+" · 新动作"))
    return result,dict(**meta,plan=plan)
