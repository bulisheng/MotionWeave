"""Retrieve a saved, rigged character at a chosen pose without asking a model to redraw it."""
from copy import deepcopy
from . import brief,quality
from studio import rig
from studio.rig import require,number
from toolkit.library import KINDS,validated

def neutral(p):
    """Legacy and imported works must never silently inherit a built-in mascot."""
    from toolkit import board
    kind=KINDS[p['format']]
    require(kind!='direction',"请先选择作品")
    title=p['title'][:36]
    product='web' if kind=='board' else 'game'
    medium={'map':'pixel','character':'cel','surface':'cel','board':'pen'}[kind]
    colors=brief.MEDIA[medium]['colors'] if kind!='board' else list(board.PALETTE[p['palette']][:4])
    name=p['title'][:20]
    job={'map':'保留现有路线和地形，明确出入口','board':'确认画板用途和主要操作',
         'character':'沿用已有造型与关节，只调整动作','surface':'保留现有绑定与贴图，检查动作节奏'}[kind]
    return brief.validate(brief.template(title,product,medium,"",job,"",colors,[name,"","","","",""]))


def compatible(doc,d):
    # Only guard the binding of a character. A board can reference multiple cast members.
    if doc.get("format")!=rig.FORMAT or not doc.get('brief'):return
    owner=doc.get('boundMember',doc["brief"]["active"])
    require(owner==d["active"],"当前设定与原绑定属于不同角色。请切回对应档案，或在角色原稿库中打开正确角色。")


def list_cast(lib,project=None,member=None):
    records=[]
    for item in lib.list():
        if item['kind']!='character':continue
        if project is not None and item.get('direction')!=project:continue
        if member is not None and item.get('member')!=member:continue
        records.append(item)
    return records


def frame(lib,key,revision=None,clip=None,position=0.0,size=1024):
    from toolkit import service
    p=lib.read(key,revision)
    require(p["format"]==rig.FORMAT,"请从原稿库选择一个角色")
    name=clip or p["clips"][0]["name"]
    im=service.actor_image(p,name,number(position,0,1),size)
    require(im.getbbox(),"这一帧主体为空")
    return im.crop(im.getbbox()),p,name


def plate(lib,board,actor,revision=None,clip=None,position=0.0):
    from toolkit import service,board as design
    require(board['format']==design.FORMAT and board.get('brief'),"请先选择带项目设定的目标画板")
    require('art' not in board['brief']['locks'],"主图已锁定，请先解锁。")
    rev=revision or lib.revision(actor)
    photo,source,name=frame(lib,actor,rev,clip,position)
    out=service.attach(deepcopy(board),photo)
    out['scale']=board['scale']
    out["origin"]=quality.render_hash(source)
    out["sourcePose"]=dict(id=actor,revision=rev,clip=name,position=position)
    out=validated(out)
    quality.enforce(board,out)
    for k in ('brand','title1','title2','overline','composition','description','button','action','minutes','scale','brief'):
        require(out[k]==board[k],"复用造型时不得改动文案、构图及项目设定")
    return out
