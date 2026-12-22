"""The examples are recorded generations; opening one never spends credits."""
import json
from functools import lru_cache
from copy import deepcopy
from studio.rig import ROOT,require
from . import brief,drawing

@lru_cache(maxsize=5)
def record(key):
    require(key in ("focus","keeper","post","muhe"),"没有该角色样例")
    return json.loads((ROOT/"directions"/(key+".json")).read_text(encoding="utf8"))


def character_brief(key):
    d=deepcopy(record(key)['brief'])
    if key=='muhe':d['product']='game'
    if key=='keeper':
        d.update(use='从长喙和钥匙识别守桥人正在侧身等信',subject='海鹭守桥人单腿站立，红披肩下面露出黄铜钥匙')
    return d


def actor(key="post"):
    r=record(key)
    return drawing.character(r['plan'],character_brief(key),r['model']['provider']+" · "+r['model']['model'],r['prompt'])[0]


def town():
    from toolkit import scene
    info=json.loads((ROOT/"deliverables/map-plan.json").read_text(encoding="utf8"))
    p=scene.make(info['plan'])
    p.update(brief=brief.get("valley"))
    return p


def canvas(key="post",published=False):
    from toolkit import board,paint
    from studio.rig import b64
    if key=="valley":
        data=json.loads((ROOT/"deliverables/board-plan.json").read_text(encoding="utf8"))["plan"]
        im=paint.compose(town(),only={"land","props"})
        info=brief.get("valley")
        return board.make(dict(data,brief=info,title="云隐夜灯镇",name="Lantern",image=b64(im.crop(im.getbbox())),composition="cover",
                               action="subject",overline="夜游路线图",button="放大路线图",description="从西南渡口出发，过木桥，沿石阶上到灯塔。"))
    if key=="focus":
        rec=record(key)
        data=json.loads((ROOT/"deliverables/focus-copy.json").read_text(encoding="utf8"))["plan"]
        if published:
            copy=json.loads((ROOT/"directions/reading.json").read_text(encoding='utf8'))
            data.update(title1=copy["title1"],title2=copy["title2"],description=copy["description"])
        return board.make(dict(data,title="拾刻",name="Focus",brief=rec['brief'],drawing=rec['plan'],iconLayers=["Case","Dial"],composition="utility",action="timer"))
    r=record(key)
    lead=key=="post"
    return board.make(dict(title="渡口邮局 · "+brief.cast(r['brief'])['name'],name="Letter" if lead else "Key",
          brand="渡口邮局",overline="沿江信使图鉴 / "+("雨燕" if lead else "海鹭"),title1="风起时" if lead else "桥头有人",
          title2="仍要送达" if lead else "等一封信",description="阿渡衔住信封的一角，贴着浪尖，向最后一班渡船追去。" if lead else "桥伯停在老渡口，披肩下面藏着信箱的最后一把钥匙。",
          button="查看信使原画" if lead else "查看守桥人原画",brief=character_brief("post" if lead else "keeper"),drawing=r["plan"],composition="folio",action="subject"))
