"""A self-contained review sheet with anonymous A/B choices and local ballot aggregation."""
import base64
from hashlib import sha256
import json
from studio.rig import ROOT,require,encode_png,word
from . import brief,quality

def uri(data):
    return 'data:image/png;base64,'+base64.b64encode(data).decode('ascii')


def page(groups):
    from studio.pack import dumps
    require(1<=len(groups)<=10,"单次盲选需 1 至 10 组作品")
    # One-way IDs are for mixing prevention and deduplication, not for verifying the identity of a voter.
    key=sha256(dumps(groups).encode("utf8")).hexdigest()[:24]
    payload=dumps(dict(poll=key,groups=groups)).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    return (ROOT/'workbench/review.html').read_text(encoding='utf8').replace('__CONTENT__',payload).encode("utf8")


def pair(one,two,task,view='web',clip=None,other_clip=None,ground='paper',labels=('原稿','候选稿')):
    from toolkit import board,service
    from toolkit.library import KINDS
    from PIL import Image
    require(one['format']==two['format'] and one["format"]!=brief.FORMAT,"请选择同类作品")
    kind=KINDS[one['format']]
    require(ground in ("paper","dark","light"),"比较底色无效")
    matte=(one.get("brief") or {}).get("colors",["#F3EBD6"])[0] if ground=="paper" else {"dark":"#17222D","light":"#FAF7F0"}[ground]
    task=word(task,130)
    def art(p,name):
        if kind in ('character','surface'):
            frames=[]
            for phase in (0,.18,.38,.6,.81):
                pic=service.preview(p,clip=name,position=phase)
                pic.thumbnail((520,520))
                frame=Image.new("RGBA",pic.size,matte)
                frame.alpha_composite(pic.convert("RGBA"))
                frames.append(uri(encode_png(frame)))
            return frames
        require(view in board.SIZES,"画幅无效")
        return [uri(encode_png(service.preview(p,view=view)))]
    a=art(one,clip);b=art(two,other_clip)
    require(a!=b,"两份输出看起来完全相同。请检查所选画幅、姿势与版本。")
    return page([dict(task=task,labels=labels,mode='work',arts=[a,b])])


def example(review,samples):
    groups=[dict(task='哪个轮廓更像一只飞行中的雨燕？',mode='shape',labels=['雨燕','海鹭'],
                 arts=[[uri((samples/k/'shape48.png').read_bytes())] for k in ('Adu','Qiaobo')])]
    for name,task in [('post','给沿江邮局做一张信使图鉴。哪一版更容易看清信使在做什么？'),
                      ('focus','读者准备放下手机，开始一轮专注。哪一版更容易让人立刻知道下一步？'),
                      ('valley','给玩家看一条夜游路线。哪一版更容易辨认桥、灯塔和道路？')]:
        groups.append(dict(task=task,mode='work',labels=['经典版','新版'],arts=[[uri((review/'blind'/(name+'-'+k+'.png')).read_bytes())] for k in ('classic','new')]))
    return page(groups)
