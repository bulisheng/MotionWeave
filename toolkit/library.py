"""Append-only project revisions and local view handoff for GUI, MCP and CLI."""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import re
import secrets
import sys
import time
from studio.rig import require, identifier, InputError, ROOT, validate as check_actor
from studio.pack import dumps
from . import scene,board,mesh,playtest
from artroom import brief,quality

CHECKERS={playtest.FORMAT:playtest.validate,brief.FORMAT:brief.validate,"motionweave-1":check_actor,scene.FORMAT:scene.validate,board.FORMAT:board.validate,mesh.FORMAT:mesh.validate}
KINDS={playtest.FORMAT:'level',brief.FORMAT:"direction","motionweave-1":"character",scene.FORMAT:"map",board.FORMAT:"board",mesh.FORMAT:"surface"}
LIMIT=64*1024*1024


def default_root():
    return (Path(sys.executable).parent if getattr(sys,"frozen",False) else ROOT)/"Workspace"


def validated(project):
    require(isinstance(project,dict) and project.get("format") in tuple(CHECKERS),"无法识别工程类型")
    clean=CHECKERS[project["format"]](project)
    if project["format"]==brief.FORMAT:return clean
    return quality.preserve(project,clean)


def write_new(path,blob):
    """Open a unique filename, then atomically publish. Result files are never replaced."""
    require(not path.exists(),"同名文件已存在")
    staging=path.with_name("."+path.name+"-"+secrets.token_hex(6)+".part")
    try:
        with staging.open("xb") as out:
            out.write(blob)
            out.flush()
            os.fsync(out.fileno())
        if os.name=="nt":
            os.rename(staging,path)
        else:
            os.link(staging,path)
    finally:
        staging.unlink(missing_ok=True)


def json_bytes(value):
    raw=dumps(value).encode("utf8")
    require(len(raw)<=LIMIT,"工程大于 64 MiB，请降低贴图分辨率或采样密度")
    return raw


def validate_id(key):
    require(isinstance(key,str) and re.fullmatch(r"mw[a-f0-9]{14}",key),"作品 ID 无效")
    return key


def summary(doc,key,rev):
    kind=KINDS[doc["format"]]
    info=dict(id=key,revision=rev,kind=kind,title=doc["title"],name=doc.get("name","Guide"))
    if kind=="direction":
        return dict(info,medium=doc['medium'],product=doc['product'],active=brief.cast(doc)['name'],count=len(doc['cast']))
    if doc.get('brief'):
        info.update(medium=doc['brief']['medium'],direction=doc['brief']['title'])
        if kind=='character':
            owner=doc.get('boundMember',doc['brief']['active'])
            active=next((c['name'] for c in doc['brief']['cast'] if c['id']==owner),doc['title'])
            info.update(member=owner,character=active)
    info['stage']=quality.signature_state(doc)
    if kind=='level':
        route=scene.audit(doc['world'])
        return dict(info,actor=doc['actor']['title'],map=doc['world']['title'],clip=doc['clip'],steps=len(route['path']),checks=route['issues'])
    if kind=="map":
        r=scene.audit(doc)
        info.update(theme=doc["theme"],objects=len(doc["objects"]),layers=len(doc["layers"]),walkable=r["walkable"],checks=r["issues"])
    elif kind=="surface":
        clip=doc["clip"]
        info.update(duration=clip["duration"],frames=len(clip["times"]),version=clip["version"],pieces=len(clip["keys"]))
    elif kind=="character":
        info.update(bones=len(doc["bones"]),clips=[c["name"] for c in doc["clips"]])
    else:info.update(brand=doc["brand"],palette=doc["palette"])
    return info


class Library:
    def __init__(self,directory=None):
        self.root=Path(directory or default_root()).expanduser().resolve()
        self.root.mkdir(parents=True,exist_ok=True)
        for key in ("projects","inbox","exports","commands"):
            self.path(key).mkdir(exist_ok=True)

    def path(self,*pieces):
        dest=self.root.joinpath(*pieces)
        resolved=dest.resolve()
        require(resolved.is_relative_to(self.root) and dest==resolved,"路径离开作品目录或含软链接")
        return dest

    def new_key(self):
        return 'mw'+secrets.token_hex(7)

    def versions(self,key):
        folder=self.path('projects',validate_id(key))
        if not folder.exists():return []
        return sorted(int(p.stem) for p in folder.glob('*.json') if re.fullmatch(r'\d{7}',p.stem))

    def revision(self,key):
        revisions=self.versions(key)
        require(revisions,"没有该作品")
        return revisions[-1]

    def read(self,key,rev=None,project=True):
        version=rev or self.revision(key)
        require(type(version) is int and 1<=version<10000000,"版本号不正确")
        name=f"{version:07d}"
        path=self.path('projects',validate_id(key),name+'.json')
        require(path.is_file() and path.stat().st_size<=LIMIT,"版本不存在或超出大小限制")
        if not project:
            meta=self.path('projects',key,name+'.info')
            if meta.exists() and meta.stat().st_size<100000:
                return json.loads(meta.read_text(encoding='utf8'))
        data=validated(json.loads(path.read_text(encoding='utf8')))
        return data if project else summary(data,key,version)

    def list(self):
        rows=[]
        for f in self.path("projects").iterdir():
            if not re.fullmatch('mw[a-f0-9]{14}',f.name):continue
            try:rows.append(self.read(f.name,project=False))
            except (OSError,ValueError,KeyError,TypeError):continue
        return sorted(rows,key=lambda item:item.get("updated",""),reverse=True)

    def save(self,document,key=None,base=None):
        clean=validated(document)
        blob=json_bytes(clean)
        if not key:
            require(base in (None,0),"新作品不能指定旧版")
            key=self.new_key()
            folder=self.path('projects',key)
            folder.mkdir()
            rev=1
        else:
            validate_id(key)
            require(type(base) is int and self.revision(key)==base,"作品有新版。请先另存副本，或重新载入最新版再编辑。")
            quality.enforce(self.read(key,base),clean)
            rev=base+1
        name=f"{rev:07d}"
        meta=summary(clean,key,rev)
        meta['updated']=datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        try:
            write_new(self.path('projects',key,name+'.json'),blob)
        except (InputError,FileExistsError) as exc:
            raise InputError("出现并发新版本，请重新载入或另存副本") from exc
        write_new(self.path('projects',key,name+'.info'),json_bytes(meta))
        return meta

    def output(self,name,ext,data):
        stem=identifier(name)
        tag=time.strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
        path=self.path('exports',stem+'-'+tag+ext)
        write_new(path,data)
        return dict(file=path.name,path=str(path),bytes=len(data))

    def inbox(self,filename):
        require(isinstance(filename,str) and len(filename)<140 and not any(s in filename for s in ('/','\\',':','..')) and not filename.startswith('.'),"只接受 inbox 内普通文件名")
        path=self.path("inbox",filename)
        require(path.is_file() and path.stat().st_size<=LIMIT,"inbox 中没有该文件或文件太大")
        return path.read_bytes()

    def send(self,key,action,options):
        rev=self.revision(key)
        uid=f"{time.time_ns():020d}-"+secrets.token_hex(5)
        event=dict(id=key,action=action,revision=rev,params=options,uid=uid)
        write_new(self.path('commands',uid+'.json'),json_bytes(event))
        return dict(status='queued',**event)

    def mailbox(self,since):
        ids=sorted(p.stem for p in self.path('commands').glob('*.json') if re.fullmatch(r'[0-9]{20}-[a-f0-9]{10}',p.stem))
        if since is None:return dict(cursor=ids[-1] if ids else "",events=[])
        require(isinstance(since,str),"游标无效")
        recent=[uid for uid in ids if uid>since][:16]
        records=[]
        for uid in recent:
            path=self.path("commands",uid+'.json')
            if path.stat().st_size<5000:
                records.append(json.loads(path.read_text(encoding="utf8")))
        return dict(cursor=recent[-1] if recent else since,events=records)

    def ack(self,uid,status=None):
        require(re.fullmatch(r'[0-9]{20}-[a-f0-9]{10}',uid) and self.path('commands',uid+'.json').exists(),"指令不存在")
        ack=self.path("commands",uid+'.ack')
        if status is not None and not ack.exists():
            require(status in ('applied','unsaved','rejected'),"未知指令状态")
            try:write_new(ack,status.encode("ascii"))
            except FileExistsError:pass
        return dict(uid=uid,status=ack.read_text(encoding='ascii') if ack.is_file() else "queued")
