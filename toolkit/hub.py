"""Local studio. The 1.x rig editor runs on the same origin in a dedicated pane."""
import base64
import json
import secrets
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit
import app
from studio import models
from studio.rig import ROOT,InputError,require,decode_image,encode_png,b64
from . import board,scene,paint,mesh,service,world_export,spineio,choreography,illustration
from .library import validated
from .transport import public_error


WEB=ROOT/"workbench"
STATIC={"/":"index.html","/desk.js":"desk.js","/desk.css":"desk.css","/surface.js":"surface.js"}
STATIC.update({"/playtest.js":"playtest.js","/playtest.css":"playtest.css","/art.css":"art.css","/art.js":"art.js"})


def routine(operation,payload,lib,all_tools=False):
    if operation in ('play-build','play-check','play-pose'):
        from . import playtest
        p=playtest.validate(payload['doc'])
        if operation=='play-build':return playtest.assemble(p)
        if operation=='play-pose':return playtest.details(p)
        return playtest.check(p,9,True)
    if operation=="game-new":
        from artroom import production
        return dict(doc=production.game_start(payload))
    if operation.startswith("art-"):
        from artroom.commands import api
        return api(operation,payload,lib)
    if operation=="boot":
        from artroom import seeds,commands
        initial=seeds.town()
        from artroom import game_design
        art=seeds.canvas("post") if all_tools else None
        from .transport import GAME_TOOLS
        cfg=commands.home_data()
        if not all_tools:cfg=game_design.prepare_catalog(cfg)
        return dict(**service.available(),modelsEnabled=models.status(),workspace=str(lib.root),
                    intro=initial,art=art,catalog=cfg,gameOnly=not all_tools,lessons=game_design.cards(),
                    cursor=lib.mailbox(None)["cursor"],registered=len(service.TOOLS if all_tools else GAME_TOOLS),roles=choreography.ROLES)
    if operation=="list":return dict(projects=lib.list())
    if operation=='palette':
        theme=payload['theme']
        require(theme in scene.THEMES,'未知主题')
        style=paint.style_of({'brief':payload.get('brief')}) if payload.get('brief') else ()
        return dict(icons={k:b64(paint.prop(theme,k,1,style)[0]) for k in scene.PROPS},
                    actor=b64(service.actor_image(service.preset('character','milo'),position=.4,size=172)))
    if operation=="open":
        rev=payload.get('revision') or lib.revision(payload["id"])
        return dict(meta=lib.read(payload["id"],rev,False),doc=lib.read(payload["id"],rev))
    if operation=="save":return lib.save(payload['doc'],payload.get("id"),payload.get("base"))
    if operation=="mail":return lib.mailbox(payload.get("cursor"))
    if operation=="ack":return lib.ack(payload["uid"],payload["status"])
    if operation=="compare":return mesh.compare(payload["doc"],payload["reference"],12)
    if operation=="sample":
        kind=payload["kind"]
        if kind=='board' and payload["key"]=="focus":
            label=json.loads((ROOT/"deliverables/focus-copy.json").read_text(encoding="utf8"))
            asset=json.loads((ROOT/"deliverables/focus-art.json").read_text(encoding="utf8"))
            return dict(doc=board.make(dict(label['plan'],illustration=asset["plan"])))
        if kind=="surface":
            return dict(doc=spineio.import_zip((ROOT/"examples/Puffstar.zip").read_bytes(),name="Puffstar"))
        return dict(doc=service.preset(kind,payload["key"]))
    if operation=="raw":
        raw=base64.b64decode(payload["data"],validate=True)
        if payload.get("list"):
            data=spineio.Reader(*spineio.extract(raw))
            return dict(clips=list(data.clips),version=data.version,pma=data.pma)
        return dict(doc=service.from_file(payload["file"],raw,payload.get("options",{})))
    if operation=="bitmap":
        doc=validated(payload["doc"])
        im=decode_image(payload["data"],False)
        return dict(doc=service.attach(doc,im,payload.get("label","自定义层"),as_prop=payload.get("asProp",False)))
    if operation=="scene":return world_export.preview(scene.validate(payload["doc"]))
    if operation=="board":
        b=board.validate(payload["doc"])
        layout=payload["layout"]
        art=board.render(b,layout,2 if layout=="app" else 1)
        return dict(image=b64(art.im),labels=art.labels)
    if operation=="convert":
        doc=validated(payload["doc"])
        return dict(doc=service.repurpose(doc,payload.get("palette","lake"),payload.get("position",.4),payload.get("clip")))
    if operation=="change":
        return dict(doc=mesh.adjust(payload["doc"],**payload["changes"]))
    if operation=="ai":
        provider=payload["provider"]
        require(provider=="local" or payload.get("confirmCloud") is True,"云端操作需要确认")
        if payload["kind"]=="visual":
            require(provider=="codex","矢量图形目前需要 Codex")
            art,info=models.infer(provider,payload.get("modelName"),illustration.SYNTAX,payload["prompt"],illustration.schema())
            return dict(illustration=illustration.validate(art),info=info)
        if payload["kind"]=="surface":
            doc,report=choreography.direct(payload["doc"],payload["prompt"],provider,payload.get("modelName"),
                                          payload.get("loop",True),payload["binding"])
            return dict(doc=doc,info=report)
        require(payload["kind"] in ("board","map"),"请使用对应的生成入口")
        doc,report=service.generate(payload["kind"],payload["prompt"],provider,payload.get("modelName"))
        if doc["format"]==board.FORMAT and payload.get("image"):
            doc=board.validate(dict(doc,image=payload["image"]))
        if doc['format']==board.FORMAT and payload.get('illustration'):
            doc=board.validate(dict(doc,illustration=payload['illustration']))
        return dict(doc=doc,info=report)
    if operation=="export":
        doc=validated(payload["doc"])
        fmt=payload["format"]
        if fmt=="png":
            image=service.preview(doc,view=payload.get("view","web"),position=payload.get("position",0.4),x=payload.get("x",0),y=payload.get("y",0))
            return encode_png(image)
        require(fmt in ("project","godot","unity","both","zip"),"未知格式")
        return service.export_bytes(doc,fmt,payload.get("clip"))[0]
    raise InputError("未知的工作台操作")


class Handler(app.Handler):
    def end_headers(self):
        # Only the bundled legacy page can be framed, and only by this local origin.
        if self.path=="/animator":
            self._headers_buffer=[line.replace(b"frame-ancestors 'none'",b"frame-ancestors 'self'").replace(b'X-Frame-Options: DENY',b'X-Frame-Options: SAMEORIGIN')
                                  for line in self._headers_buffer]
        super().end_headers()

    def do_GET(self):
        path=urlsplit(self.path).path
        if self.headers.get("Host")!=self.server.host:return self.reply({},403)
        if path in ["/demo-"+k+".png" for k in ("post","keeper","letter","focus","valley","muhe","windmill")]+["/style-"+k+".png" for k in ("press","cel","pen","pixel")]:
            return self.reply((ROOT/"directions"/path[1:]).read_bytes(),mime="image/png")
        if path=="/animator":
            content=(app.WEB/"index.html").read_bytes().replace(b'__MW_SESSION__',self.server.token.encode())
            tweaks=b'<style>.top .brand,.top #open,.top #save,.top #export,.top #samples{display:none}.top{height:43px}.top #help{margin-left:auto}:root{--top:43px}</style>'
            return self.reply(content.replace(b"</head>",tweaks+b"</head>"),mime=app.CONTENT[".html"])
        if path=="/app.js":
            return self.reply((app.WEB/"app.js").read_bytes()+b'\n'+(WEB/"bridge.js").read_bytes(),mime=app.CONTENT[".js"])
        if path in STATIC:
            file=WEB/STATIC[path]
            content=file.read_bytes().replace(b"__MW_SESSION__",self.server.token.encode()) if path=="/" else file.read_bytes()
            return self.reply(content,mime=app.CONTENT[file.suffix])
        super().do_GET()

    def do_POST(self):
        if not self.path.startswith('/kit/'):return super().do_POST()
        s=self.server
        if (self.headers.get("Host")!=s.host or self.headers.get('Origin',s.origin)!=s.origin or
            not secrets.compare_digest(self.headers.get("X-MotionWeave","").encode(),s.token.encode()) or
            self.headers.get_content_type()!="application/json"):
            return self.reply(dict(error="会话已失效，请重新打开本机工作台"),403)
        n=self.headers.get("Content-Length","")
        if not n.isdigit() or len(n)>9 or int(n)>app.MAX_BODY:return self.reply(dict(error="文件过大"),413)
        op=self.path[5:]
        s.last=time.monotonic()
        if not s.workers.acquire(blocking=False):
            return self.reply(dict(error="请稍后再试"),429)
        taken=False
        try:
            if op in ('ai','art-run'):
                taken=s.model_lock.acquire(blocking=False)
                require(taken,"模型正在生成，未重复调用")
            body=json.loads(self.rfile.read(int(n)).decode("utf-8"))
            require(isinstance(body,dict),"请求无效")
            result=routine(op,body,s.lib,s.all_tools)
            self.reply(result,mime="application/octet-stream" if isinstance(result,bytes) else None)
        except ConnectionError:
            pass
        except Exception as exc:
            self.reply(dict(error=public_error(exc)),400)
        finally:
            if taken:s.model_lock.release()
            s.last=time.monotonic()
            s.workers.release()


def create(lib,port,all_tools=False):
    server=app.Server(port)
    server.RequestHandlerClass=Handler
    server.lib=lib
    server.all_tools=all_tools
    return server


def run(lib,port=17428,no_browser=False,all_tools=False):
    require(0<=port<=65535,"端口范围 0 到 65535")
    try:server=create(lib,port,all_tools)
    except OSError:
        if no_browser:raise
        server=create(lib,0,all_tools)
    if sys.stdout:print(server.origin,flush=True)
    if not no_browser:app.desktop(server.origin+"/")
    threading.Thread(target=app.monitor,args=(server,0 if no_browser else 240),daemon=True).start()
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        models.local.close()
        server.server_close()
