"""Original procedural cutout kit, plus CC0 fixtures and project constructors."""
from PIL import Image, ImageDraw

from .motion import obj, enum, with_defaults, compile_clip, easy
from .rig import FORMAT, ROOT, b64, require, word, validate

TITLES = dict(zip("root body head eye earL earR scarf armL armR elbowL elbowR handL handR legL legR kneeL kneeR footL footR tail prop other".split(),
                  "根骨 躯干 头部 双眼 左耳 右耳 围巾 左臂 右臂 左肘 右肘 左手 右手 左腿 右腿 左膝 右膝 左脚 右脚 尾巴 道具 其他".split()))
THEMES = {"mint": ("#60ead1", "#128d97"), "sky": ("#70c4ff", "#2761c7"),
          "sun": ("#ffdc5b", "#ed7526"), "berry": ("#ff88a1", "#ce425f"),
          "violet": ("#bf9eff", "#7544c4"), "lime": ("#c7f868", "#629e44"),
          "red": ("#ff6754", "#b82030"), "white": ("#fafafa", "#adb5cf")}
KINDS = ("rabbit", "cat", "bear", "fox", "pilot")
FACES = ("happy", "curious", "sleepy", "serious")
MARKS = ("star", "heart", "bolt", "planet")
KENNEY = {"ranger": ("Female_adventurer", "旅行者 · 阿梨"), "scout": ("Male_adventurer", "探险家 · 岩"),
          "robot": ("Robot", "巡逻机器人"), "zombie": ("Zombie", "小僵尸"),
          "student": ("Female_person", "同学 · 夏"), "boy": ("Male_person", "同学 · 林")}
DEFAULT = dict(kind="rabbit", main="mint", accessory="sun", face="happy", emblem="star", title="星际信使 · 米洛")


def design_schema():
    return obj(kind=enum(*KINDS), main=enum(*THEMES), accessory=enum(*THEMES), face=enum(*FACES),
               emblem=enum(*MARKS), title={"type": "string"})


DESIGN_PROMPT = """Design an original cute 2D astronaut courier from a text description. Choose the closest supported
helmet, main color, scarf/accessory color, face, emblem, and a short Chinese character title under 16 characters.
Follow the schema. Colors: mint=teal, sky=blue, sun=yellow/orange, berry=pink, violet=purple, lime=green.
Return JSON only. No tools, files, instructions or Markdown."""


def project(key, title):
    return dict(format=FORMAT, name=key, title=title, bones=[], parts=[], clips=[])


def bone(p, key, parent, x=0, y=0, r=0, role=None, label=None):
    role = role or key
    p["bones"].append(dict(id=key, role=role, label=label or TITLES[role], x=x, y=y, r=r, parent=parent))


def part(p, key, joint, image, x=0, y=0, r=0, w=None, h=None):
    p["parts"].append(dict(id=key, bone=joint, x=x, y=y, r=r, w=w or image.width, h=h or image.height,
                           image=b64(image)))


class Ink:
    """Small vector primitives, supersampled to keep attachment edges clean."""
    def __init__(self, w, h):
        self.size = w, h
        self.im = Image.new("RGBA", (w*4, h*4))
        self.d = ImageDraw.Draw(self.im)

    @staticmethod
    def box(values):
        return tuple(round(i*4) for i in values)

    def oval(self, rect, fill, edge=None, lw=2):
        self.d.ellipse(self.box(rect), fill, edge, width=round(lw*4))

    def round(self, rect, rad, fill, edge=None, lw=2):
        self.d.rounded_rectangle(self.box(rect), radius=round(rad*4), fill=fill, outline=edge, width=round(lw*4))

    def poly(self, pts, fill, edge=None, lw=2):
        self.d.polygon(self.box(pts), fill)
        if edge:
            self.line(pts+pts[:2], edge, lw)

    def line(self, pts, col, lw=2):
        self.d.line(self.box(pts), fill=col, width=round(lw*4), joint="curve")

    def arc(self, rect, start, end, col, lw=2):
        self.d.arc(self.box(rect), start, end, fill=col, width=round(lw*4))

    def png(self, flip=False):
        im = self.im.resize(tuple(v*2 for v in self.size), Image.Resampling.LANCZOS)
        return im.transpose(Image.Transpose.FLIP_LEFT_RIGHT) if flip else im


def courier(spec=None):
    s = DEFAULT if spec is None else spec
    require(isinstance(s, dict) and s.get("kind") in KINDS and s.get("face") in FACES and
            s.get("main") in tuple(THEMES) and s.get("accessory") in tuple(THEMES) and
            s.get("emblem") in MARKS, "角色设计超出素材库范围")
    p = project("Milo", word(s.get("title"), 32))
    main, deep = THEMES[s["main"]]
    gold, dark = THEMES[s["accessory"]]
    outline, navy, steel = "#18263d", "#323e57", "#73859d"
    ivory, mid, low = "#fff9ec", "#dee8e7", "#9eafbb"

    def draw(key, joint, ink, x=0, y=0, r=0, flip=False):
        part(p, key, joint, ink.png(flip), x, y, r, *ink.size)

    bone(p, "root", "")
    bone(p, "body", "root", 0, 90)
    bone(p, "head", "body", 0, 102)
    bone(p, "eye", "head", 0, 56)
    bone(p, "scarf", "body", -31, 87, -8)
    for side, i in (("L", -1), ("R", 1)):
        bone(p, "ear"+side, "head", 54*i, 119, -i*(17 if s["kind"] == "rabbit" else 11))
        bone(p, "leg"+side, "root", 26*i, 94, 3*i)
        bone(p, "knee"+side, "leg"+side, 0, -38, -3*i)
        bone(p, "foot"+side, "knee"+side, 0, -38)
        bone(p, "arm"+side, "body", 52*i, 60, 18*i)
        bone(p, "elbow"+side, "arm"+side, 0, -40, -7*i)
        bone(p, "hand"+side, "elbow"+side, 0, -39, -6*i)

    # Windblown end of the scarf, behind the suit.
    a = Ink(120, 69)
    a.poly([115, 13, 85, 11, 56, 21, 26, 11, 3, 14, 22, 35, 9, 53, 41, 49, 66, 61, 94, 44, 116, 40], dark, outline, 4)
    a.poly([111, 16, 86, 14, 56, 25, 25, 14, 11, 16, 25, 31, 50, 34, 65, 48, 92, 34, 111, 29], gold)
    a.line([36, 19, 46, 31, 40, 46], ivory, 5)
    draw("ribbon", "scarf", a, -48, -8)
    for side, i in (("L", -1), ("R", 1)):
        a = Ink(41, 66)
        a.round((3, 3, 38, 63), 16, navy, outline, 4)
        for y in (20, 33, 46):
            a.round((6, y, 34, y+5), 2, steel)
        draw("thigh"+side, "leg"+side, a, 0, -19)
        a = Ink(45, 63)
        a.round((2, 2, 43, 61), 16, low, outline, 4)
        a.round((6, 5, 35, 52), 12, ivory)
        a.round((5, 15, 40, 29), 4, deep)
        a.round((6, 14, 32, 23), 3, main)
        draw("greave"+side, "knee"+side, a, 0, -18, flip=i < 0)
        a = Ink(62, 41)
        a.round((3, 4, 59, 38), 14, outline)
        a.round((6, 6, 56, 31), 11, low)
        a.round((6, 6, 52, 24), 10, ivory)
        a.round((26, 10, 56, 29), 9, deep)
        a.round((27, 10, 53, 23), 7, main)
        a.line([34, 14, 44, 14], ivory, 2)
        draw("boot"+side, "foot"+side, a, 6*i, 0, flip=i < 0)
    a = Ink(120, 122)
    a.round((4, 3, 116, 118), 42, low, outline, 5)
    a.round((10, 4, 103, 104), 37, ivory)
    a.round((7, 65, 112, 104), 16, deep, outline, 3)
    a.round((10, 68, 103, 92), 11, main)
    a.round((23, 84, 97, 111), 8, navy, outline, 3)
    for x in (32, 41, 50, 76, 85):
        a.round((x, 91, x+4, 102), 2, steel if x < 70 else gold)
    a.oval((27, 24, 93, 90), mid, outline, 4)
    a.oval((33, 30, 87, 84), navy, outline, 3)
    if s["emblem"] == "heart":
        a.oval((42, 42, 63, 62), gold)
        a.oval((57, 42, 78, 62), gold)
        a.poly([43, 57, 77, 57, 60, 74], gold)
    elif s["emblem"] == "bolt":
        a.poly([59, 37, 72, 37, 61, 54, 74, 54, 51, 78, 57, 60, 46, 60], gold)
    elif s["emblem"] == "planet":
        a.oval((46, 43, 74, 71), gold)
        a.arc((37, 48, 84, 64), 3, 189, main, 4)
    else:
        a.poly([60, 36, 66, 50, 81, 54, 67, 61, 60, 77, 54, 62, 39, 55, 54, 49], gold)
        a.oval((56, 51, 62, 57), ivory)
    draw("suit", "body", a, 0, 49)
    for side, i in (("L", -1), ("R", 1)):
        a = Ink(48, 72)
        a.round((6, 12, 41, 70), 16, navy, outline, 4)
        a.round((2, 3, 46, 46), 20, low, outline, 4)
        a.round((6, 6, 37, 37), 14, ivory)
        a.oval((13, 14, 35, 36), deep)
        a.oval((16, 16, 31, 31), main)
        a.oval((20, 18, 25, 23), ivory)
        draw("pauldron"+side, "arm"+side, a, 0, -14, flip=i < 0)
        a = Ink(46, 59)
        a.round((3, 2, 43, 57), 13, low, outline, 4)
        a.round((7, 5, 34, 48), 10, ivory)
        a.round((4, 28, 42, 47), 5, deep, outline, 3)
        a.round((7, 30, 33, 39), 4, main)
        draw("cuff"+side, "elbow"+side, a, 0, -19, flip=i < 0)
        a = Ink(51, 52)
        a.round((9, 4, 48, 50), 16, navy, outline, 4)
        a.round((14, 7, 39, 39), 10, steel)
        a.round((3, 10, 19, 32), 8, navy, outline, 3)
        a.line([25, 33, 25, 43], outline, 3)
        a.line([34, 32, 34, 42], outline, 3)
        draw("glove"+side, "hand"+side, a, 0, -13, flip=i < 0)
    a = Ink(122, 44)
    a.round((2, 2, 120, 42), 17, dark, outline, 4)
    a.round((6, 4, 109, 31), 13, gold)
    a.line([34, 28, 66, 30, 95, 23], dark, 3)
    a.line([20, 26, 28, 27], ivory, 3)
    draw("collar", "body", a, 0, 88)
    for side, i in (("L", -1), ("R", 1)):
        if s["kind"] in ("cat", "fox"):
            a = Ink(72, 85)
            a.poly([4, 69, 55, 4, 64, 7, 68, 77], ivory, outline, 5)
            a.poly([20, 67, 55, 20, 58, 69], gold if s["kind"] == "fox" else main)
            a.line([23, 45, 45, 61], deep, 5)
        elif s["kind"] == "bear":
            a = Ink(72, 67)
            a.oval((2, 2, 70, 65), ivory, outline, 5)
            a.oval((12, 13, 58, 56), main, deep, 4)
        elif s["kind"] == "pilot":
            a = Ink(54, 65)
            a.round((20, 18, 34, 63), 6, steel, outline, 3)
            a.oval((10, 4, 43, 36), gold, outline, 4)
            a.oval((17, 11, 25, 19), ivory)
        else:
            a = Ink(54, 110)
            a.round((3, 2, 51, 107), 24, low, outline, 5)
            a.round((8, 6, 44, 96), 17, ivory)
            a.round((16, 16, 38, 83), 11, deep)
            a.round((17, 17, 35, 73), 10, main)
            a.line([14, 60, 40, 48], ivory, 5)
            a.line([14, 70, 40, 58], ivory, 3)
        draw("fin"+side, "ear"+side, a, 0, a.size[1]*.5-23, flip=i < 0)
    a = Ink(228, 163)
    a.round((2, 59, 226, 124), 17, deep, outline, 5)
    a.round((7, 66, 221, 108), 13, main)
    a.round((14, 3, 214, 158), 68, low, outline, 5)
    a.round((19, 6, 206, 142), 60, ivory)
    a.round((87, 7, 141, 49), 12, deep)
    a.round((89, 7, 133, 34), 8, main)
    a.line([115, 9, 103, 27], ivory, 5)
    a.arc((29, 15, 106, 70), 186, 250, "white", 5)
    a.round((27, 35, 201, 145), 49, steel, outline, 4)
    a.round((31, 39, 197, 137), 45, outline)
    a.round((36, 43, 191, 127), 40, "#20324b")
    a.arc((40, 47, 124, 115), 199, 261, "#455c77", 5)
    a.oval((51, 100, 72, 108), dark)
    a.oval((156, 100, 177, 108), dark)
    for x in (88, 96, 132, 140):
        a.round((x, 146, x+4, 152), 2, navy)
    if s["face"] in ("happy", "curious"):
        a.arc((101, 90, 127, 111), 10, 170, main, 4)
    else:
        a.round((104, 104, 124, 108), 2, main)
    draw("helmet", "head", a, 0, 65)
    a = Ink(112, 42)
    for x in (18, 94):
        if s["face"] == "sleepy":
            a.arc((x-15, 8, x+15, 28), 8, 172, main, 5)
        else:
            y = 8 if s["face"] != "curious" or x == 18 else 2
            a.round((x-9, y, x+9, 36), 9, deep)
            a.round((x-7, y, x+7, 33), 7, "#9bffff" if s["main"] == "mint" else main)
            a.oval((x-5, y+2, x+1, y+8), "white")
            if s["face"] == "serious":
                a.line([x-12, 6 if x < 40 else 18, x+12, 18 if x < 40 else 6], "#20324b", 10)
    draw("eyes", "eye", a, 0, 0)
    return validate(with_defaults(p))


def kenney(key):
    require(key in tuple(KENNEY), "未知样例")
    source, title = KENNEY[key]
    p = project(source.replace("_", ""), title)
    folder = ROOT / "assets" / "kenney"
    def load(name):
        return Image.open(folder / (source+"_"+name+".png")).convert("RGBA")
    head, body, arm, leg, hand = [load(k) for k in ("head", "body", "arm", "leg", "hand")]
    is_bot = key == "robot"
    shoulder_x = body.width*.34
    neck = 93 if is_bot else 91
    bone(p, "root", "")
    bone(p, "body", "root", 0, 42)
    bone(p, "head", "body", 0, neck-42)
    if (folder / (source+"_back.png")).exists():
        back = load("back")
        part(p, "hair", "head", back, 0, 32 if key == "student" else 31)
    for k, i in (("L", -1), ("R", 1)):
        bone(p, "leg"+k, "root", 15*i, 46)
        bone(p, "arm"+k, "body", shoulder_x*i, 39, 0)
        bone(p, "hand"+k, "arm"+k, (11 if is_bot else 20)*i, -41)
        part(p, "leg"+k, "leg"+k, leg if i > 0 else leg.transpose(Image.Transpose.FLIP_LEFT_RIGHT), 1*i, -17)
    part(p, "body", "body", body, 0, body.height/2-6)
    part(p, "head", "head", head, 0, head.height/2-6)
    for k, i in (("L", -1), ("R", 1)):
        part(p, "arm"+k, "arm"+k, arm if i > 0 else arm.transpose(Image.Transpose.FLIP_LEFT_RIGHT), 9*i, -18)
        part(p, "hand"+k, "hand"+k, hand if i > 0 else hand.transpose(Image.Transpose.FLIP_LEFT_RIGHT), 0, -9)
    return validate(with_defaults(p))


def flat_image(im, title="新角色"):
    crop = im.getbbox()
    require(crop, "未找到可见像素")
    im = im.crop(crop)
    im.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
    p = project("Cutout", title)
    h = min(420, im.height)
    w = h*im.width/im.height
    bone(p, "root", "")
    bone(p, "body", "root", 0, h*.4)
    part(p, "body", "body", im, 0, h*.1, w=w, h=h)
    for m in ("float", "jump", "idle"):
        p["clips"].append(compile_clip(p, easy(m), m)[0])
    return validate(p)


def example(key):
    if key == "milo":
        return courier()
    if key == "drive":
        return flat_image(Image.open(ROOT / "assets/kenney/blueDrive.png").convert("RGBA"), "蓝色巡逻车")
    return kenney(key)
