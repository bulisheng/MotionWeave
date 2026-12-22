"""Authoring model for isometric, layered 2D worlds. Coordinates are cells, pixels are derived."""
from heapq import heappop,heappush
from copy import deepcopy
from random import Random
from studio.rig import require, word, number, items, identifier, decode_image
from studio.motion import obj, enum, num, array

FORMAT="mw-map-2"
W,H=1280,820
N=13
DX,DY,STEP=40,20,17
ORIGIN=(640,205)
THEMES={
    "jade":("云岚青谷","#a0d9cc","#ffe6ac","#699f91","#386f70","#83c66b","#60a767","#548966","#416862","#28658b","#4fc6c0","#fcce85","#e8ad62","#e86242","#14585a","#fff4cc","#7fca8a"),
    "dawn":("杏花朝雾","#ccaadb","#ffe0bd","#b48bb4","#826793","#bed377","#94b865","#767c64","#634962","#4f7ba9","#80d8cc","#ffda9a","#e9a16a","#ec6261","#66365c","#fff5db","#ffa4bd"),
    "snow":("冬日松林","#8bb7db","#ffeac6","#8caec5","#4b7298","#f0faf5","#c1dfed","#829bb0","#456381","#4173b7","#81d3de","#f7dec0","#bba890","#c75544","#30516b","#fffbd9","#aacbe0"),
    "ember":("落枫峡谷","#ffae78","#ffe8a3","#cc8968","#965358","#eac45b","#c59646","#a96953","#624852","#276c8a","#52b9be","#ffe6b0","#dda466","#d74128","#683446","#fff1c5","#fa7438"),
    "night":("星河夜渡","#1a244e","#9771a6","#434171","#302958","#497e83","#366676","#3a4566","#242945","#283679","#4a9ace","#caa78a","#9e7766","#ec6848","#2a2851","#ffea90","#b289e8"),
}
COLORS="sky horizon ridge deep grass turf rock shadow water wave path rim red ink light leaves".split()
TILES={"grass":"草地","path":"砂石路","stone":"石板","water":"水域","bridge":"木桥","void":"移除地块"}
PROPS={"pine":"松树","bloom":"花树","stone":"岩石","bush":"灌木","house":"小屋","pagoda":"塔楼","gate":"山门","lamp":"灯笼","pool":"水草","sign":"路牌","crystal":"水晶","windmill":"风车","banner":"旗帜","chest":"宝箱"}
SOLID={"pine","bloom","stone","house","pagoda","gate","crystal","windmill","chest"}
LAYERS=[("sky","天空",.04),("peaks","远山",.16),("clouds","云海",.36),("land","地形",1),("props","建筑与植被",1),("front","前景",1.5)]
PALETTES={k:dict(zip(COLORS,v[1:])) for k,v in THEMES.items()}
DEFAULT=dict(title="云岚茶谷",theme="jade",seed=184,water="brook",landmark="pagoda",route="bend",
             hills=2,density=63,trees="mixed",features=["bridge","gate","house","lamp","sign","chest"])
PRESETS={
    "jade":DEFAULT,
    "dawn":dict(DEFAULT,title="花见小径",theme="dawn",trees="bloom",seed=813,landmark="house",water="lake"),
    "snow":dict(DEFAULT,title="雪松驿站",theme="snow",trees="pine",seed=352,landmark="windmill",water="brook"),
    "ember":dict(DEFAULT,title="红枫风车镇",theme="ember",trees="bloom",seed=772,landmark="windmill",route="steps"),
    "night":dict(DEFAULT,title="星灯古渡",theme="night",seed=191,landmark="pagoda",water="lake",features=["house","lamp","crystal","gate","banner"]),
}
def map_schema():
    return obj(title={"type":"string"},theme=enum(*THEMES),seed=num(1,999999,True),
               water=enum("brook","lake","dry"),landmark=enum("pagoda","windmill","house","crystal","gate"),
               route=enum("bend","steps","straight"),hills=num(0,3,True),density=num(10,95,True),
               trees=enum("pine","bloom","mixed"),features=array(enum("bridge","gate","house","lamp","sign","chest","crystal","banner"),1,8))


DIRECT="""You direct an isometric 2.5D map for a playable game. Return only a structured map brief.
title must be a short Chinese name under 12 characters. theme jade = green mountain valley, dawn = pink blossom,
snow = winter, ember = orange autumn, night = indigo evening. seed is an integer art variation.
water brook means a stream, lake a pond, dry no water. landmark selects the main destination.
route bend = winding, steps = switchback, straight = direct. hills is vertical relief 0-3, density 10-95 is foliage.
Use only requested features or sensible scenic accents. The engine derives walkable ground, spawn and exit from your plan.
Do not include files, code or explanations."""


def cell(i,j):
    return j*N+i


def project(i,j,z):
    return ORIGIN[0]+(i-j)*DX, ORIGIN[1]+(i+j)*DY-z*STEP


def positions():
    return [(i,j) for j in range(N) for i in range(N)]


def index(v):
    require(type(v) is int and 0<=v<N,"单元格坐标越界")
    return v


def integer(v,lo,hi):
    require(type(v) is int and lo<=v<=hi,f"整数范围 {lo} 至 {hi}")
    return v


def path_between(start,finish,walkable,tiles):
    begin=tuple(start)
    goal=tuple(finish)
    if begin not in walkable or goal not in walkable:
        return []
    parent={begin:None}
    cost={begin:0}
    q=[(0,begin)]
    while q:
        distance,p=heappop(q)
        if cost[p]!=distance:continue
        if p==goal:
            route=[]
            while p is not None:
                route.append(list(p))
                p=parent[p]
            return route[::-1]
        x,y=p
        for other in ((x+1,y),(x,y-1),(x-1,y),(x,y+1)):
            if other in walkable and abs(walkable[other]-walkable[p])<=1:
                cost2=distance+(6 if tiles[cell(*other)]['kind']=='grass' else 1)
                if cost2>=cost.get(other,100000):continue
                parent[other]=p
                cost[other]=cost2
                heappush(q,(cost2,other))
    return []


def planned_route(kind):
    corners={"bend":[(2,10),(4,10),(4,8),(8,8),(8,6),(7,6),(7,4),(9,4),(9,2)],
             "steps":[(2,10),(2,7),(6,7),(6,10),(9,10),(9,6),(4,6),(4,4),(9,4),(9,2)],
             "straight":[(2,10),(5,10),(5,6),(9,6),(9,2)]}[kind]
    line=[]
    for (x,y),(u,v) in zip(corners,corners[1:]):
        while (x,y)!=(u,v):
            line.append((x,y))
            x+=(u>x)-(u<x)
            y+=(v>y)-(v<y)
    return line+[corners[-1]]


def make(plan=None):
    spec=dict(DEFAULT,**(plan or {}))
    for field,sub in map_schema()["properties"].items():
        if "enum" in sub:require(spec[field] in sub["enum"],"地图参数不属于支持的选项")
        if sub["type"]=="integer":integer(spec[field],sub["minimum"],sub["maximum"])
    require(type(spec["features"]) is list and len(spec["features"])<=8 and all(k in map_schema()["properties"]["features"]["items"]["enum"] for k in spec["features"]),"无效景物类型")
    seed=spec["seed"]
    rng=Random(seed)
    route=planned_route(spec["route"])
    terrain=[]
    for x,y in positions():
        block=max(0,(6-y)//2)+(1 if x<3 and 2<y<6 else 0)
        if x>=8 and y<5:block=max(5-y,block)
        z=min(spec["hills"],block)
        kind="grass"
        if (x+y<3 or x+y>21 or abs(x-y)>10 or (x+y in (3,21) and rng.random()>.35)):
            kind="void";z=0
        if kind!="void":
            if spec["water"]=="brook" and x==6+(y//4)%2 and y not in (3,4,5):
                kind="water";z=0
            if spec["water"]=="brook" and ((x,y) in ((6,3),(7,3),(7,4),(7,5),(6,7),(6,8),(7,11),(7,12))):
                kind="water";z=0
            if spec["water"]=="lake" and ((x-4)**2+(y-6)**2<=6 or (x,y) in ((1,6),(0,6),(0,7))):
                kind="water";z=0
        if (x,y) in route:
            kind="bridge" if kind=="water" else ("stone" if y<=3 else "path")
            z=min(max(0,5-y),spec["hills"])
        terrain.append(dict(kind=kind,z=z))
    scene=dict(format=FORMAT,name="Valley"+str(seed),title=word(spec["title"],32),theme=spec["theme"],seed=seed,tiles=terrain,
               objects=[],textures={},spawn=list(route[0]),exit=list(route[-1]),layers=[dict(id=i,label=n,visible=True,alpha=1,depth=z) for i,n,z in LAYERS])
    busy=set(route)
    def add(kind,x,y,scale=1,solid=None):
        if (x,y) in busy or terrain[cell(x,y)]["kind"] in ("void","bridge"):
            return
        if terrain[cell(x,y)]["kind"]=="water" and kind!="pool":return
        busy.add((x,y))
        scene["objects"].append(dict(id="p"+str(len(scene["objects"])+1),kind=kind,i=x,j=y,scale=round(scale,2),
                                     solid=(kind in SOLID if solid is None else solid),dx=0,dy=0))
    add(spec["landmark"],8,2,1.18)
    pts={"gate":[(3,9)],"lamp":[(5,9),(8,4),(7,7),(3,10),(10,4)],"sign":[(2,9)],"house":[(3,5),(10,7)],
         "chest":[(10,3)],"crystal":[(3,8),(9,7),(6,3)],"banner":[(4,9),(10,5)]}
    for kind in spec["features"]:
        for x,y in pts.get(kind,[]):add(kind,x,y,.98 if kind=="house" else 1)
    for x,y in positions():
        if (x,y) in busy:continue
        k=terrain[cell(x,y)]["kind"]
        if k=="water":
            if rng.random()<.21:add("pool",x,y,.8,False)
            continue
        if k!="grass":continue
        margin=(x<=1 or x>=11 or y<=1 or y>=11)
        if rng.random()>(.68 if margin else .28)*spec["density"]/63:continue
        tree=rng.choice(["pine","bloom"]) if spec["trees"]=="mixed" else spec["trees"]
        kind=rng.choice([tree,tree,tree,"stone","bush"]) if margin else rng.choice([tree,"bush","bush","stone"])
        if (x+1,y) in busy or (x,y-1) in route:kind=rng.choice(["bush","stone"])
        if x>=9 and y>=9:kind="bush" if rng.random()<.55 else tree
        add(kind,x,y,rng.uniform(.66,1.16))
    return validate(scene)


def blank():
    return dict(make(DEFAULT),name="Blank",title="空白地图",objects=[],tiles=[dict(kind="grass",z=0) for _ in range(N*N)])


def validate(scene):
    require(isinstance(scene,dict) and scene.get("format")==FORMAT,"请选择织动地图工程")
    require(scene.get('theme') in tuple(THEMES),"未知地图主题")
    s=dict(format=FORMAT,name=identifier(scene['name']),title=word(scene["title"],42),theme=scene["theme"],
           seed=integer(scene["seed"],1,999999),tiles=[],objects=[],layers=[],textures={})
    for key in ("spawn","exit"):
        pos=scene[key];require(isinstance(pos,list) and len(pos)==2,"出入口必须是两个整数")
        s[key]=[index(v) for v in pos]
    for t in items(scene['tiles'],N*N,N*N):
        require(t.get('kind') in tuple(TILES),"未知地块")
        s['tiles'].append(dict(kind=t['kind'],z=integer(t['z'],0,5)))
    textures=scene.get("textures",{})
    require(isinstance(textures,dict) and len(textures)<=24,"自定义素材最多 24 个")
    area=0
    for k,v in textures.items():
        require(identifier(k).startswith("user"),"自定义素材标识须以 user 开头")
        im=decode_image(v)
        require(max(im.size)<=1536 and im.getbbox(),"自定义 PNG 边长请控制在 1536 以内")
        area+=im.width*im.height
        require(area<=8500000,"自定义图片总像素过多")
        s['textures'][k]=v
    seen=set()
    for o in items(scene["objects"],180,0):
        k=identifier(o['id'])
        require(k not in seen,"地图物件编号重复")
        seen.add(k)
        require(o["kind"] in tuple(PROPS)+tuple(textures),"未知素材")
        require(isinstance(o["solid"],bool),"碰撞开关应为布尔值")
        s["objects"].append(dict(id=k,kind=o["kind"],i=index(o["i"]),j=index(o["j"]),solid=o["solid"],
                                 scale=number(o["scale"],.25,3),dx=number(o.get("dx",0),-300,300),dy=number(o.get("dy",0),-300,300)))
    seen=set()
    for layer in items(scene["layers"],len(LAYERS)+12,len(LAYERS)):
        k=identifier(layer["id"])
        normal=k in [l[0] for l in LAYERS]
        require((normal or (k.startswith("plate") and layer.get("texture") in textures)) and k not in seen,"层标识非法或重复")
        require(isinstance(layer["visible"],bool),"图层开关无效")
        seen.add(k)
        depth=number(layer["depth"],0,2.5)
        if k in ("land","props"):depth=1
        s["layers"].append(dict(id=k,label=word(layer["label"],24),visible=layer["visible"],
                                alpha=number(layer["alpha"],0,1),depth=depth))
        if not normal:
            s["layers"][-1].update(texture=layer["texture"],x=number(layer.get("x",W/2)),y=number(layer.get("y",H/2)),
                                   scale=number(layer.get("scale",1),.05,5))
    require(all(row[0] in seen for row in LAYERS),"地图缺少基础图层")
    if scene.get("brief"):
        from artroom import brief
        s["brief"]=brief.validate(scene["brief"])
    return s


def audit(s):
    solid={(p["i"],p["j"]) for p in s["objects"] if p["solid"]}
    walkable={(i,j):s["tiles"][cell(i,j)]["z"] for i,j in positions() if
              s["tiles"][cell(i,j)]["kind"] not in ("void","water") and (i,j) not in solid}
    path=path_between(s['spawn'],s['exit'],walkable,s['tiles'])
    issues=[]
    if tuple(s["spawn"]) not in walkable:issues.append("起点被阻挡")
    if tuple(s["exit"]) not in walkable:issues.append("终点被阻挡")
    if s["spawn"]==s["exit"]:issues.append("起点和终点重合")
    if not path:issues.append("起点到终点不通，请检查水域、障碍和高差")
    if any(s['tiles'][cell(o["i"],o["j"])]["kind"]=="void" for o in s["objects"]):issues.append("有物件悬在空地上")
    if any(not l["visible"] or l["alpha"]==0 for l in s["layers"] if l["id"]=='land'):issues.append("地形层已隐藏")
    if any(o["solid"] and (abs(o["dx"])>DX or abs(o["dy"])>DY) for o in s["objects"]):issues.append("有碰撞物件的贴图偏离所在格")
    return dict(ok=not issues,issues=issues,path=path,walkable=len(walkable),
                blocked=[[i,j] for i,j in positions() if (i,j) not in walkable],
                nodes=[dict(i=i,j=j,x=project(i,j,z)[0],y=project(i,j,z)[1],z=z) for (i,j),z in walkable.items()])


def edit(source,operations):
    s=deepcopy(source)
    for op in items(operations,128):
        cmd=op["op"]
        if cmd in ("paint","place","spawn","exit"):
            x=index(op["i"]);y=index(op["j"])
        if cmd=="paint":
            entry=s["tiles"][cell(x,y)]
            entry.update({k:op[k] for k in ("kind","z") if k in op})
        elif cmd in ("spawn","exit"):s[cmd]=[x,y]
        elif cmd=="place":
            kind=op["kind"]
            s["objects"].append(dict(id=op["id"],kind=kind,i=x,j=y,solid=op.get("solid",kind in SOLID),
                                     scale=op.get("scale",1),dx=op.get("dx",0),dy=op.get("dy",0)))
        elif cmd in ("object","delete","layer"):
            group=s["layers" if cmd=="layer" else "objects"]
            item=next((o for o in group if o["id"]==op["id"]),None)
            require(item is not None,"没有这个图层或物件")
            if cmd=="delete":group.remove(item)
            else:
                for k in set(item)&set(op)-{"id"}:item[k]=op[k]
        elif cmd=="reorder":
            found=next((l for l in s["layers"] if l["id"]==op["id"]),None)
            require(found is not None,"层不存在")
            s["layers"].remove(found)
            s["layers"].insert(integer(op["index"],0,len(s["layers"])),found)
        elif cmd=="drop-layer":
            require(str(op["id"]).startswith("plate"),"只能移除用户添加的层")
            s["layers"]=[l for l in s["layers"] if l["id"]!=op["id"]]
        elif cmd=="style":
            for k in ("theme","title"):s[k]=op.get(k,s[k])
        else:require(False,"未知的地图编辑操作")
    return validate(s)
