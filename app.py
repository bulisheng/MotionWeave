"""MotionWeave desktop launcher and local-only editor API."""
import argparse
import base64
import binascii
import io
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from studio.characters import TITLES, KENNEY, example
from studio.director import generate
from studio.importers import aligned, psd, spine_zip
from studio.models import DEFAULTS, status, local
from studio.motion import LABEL, compile_clip, easy
from studio.pack import dumps, package
from studio.rig import ROOT, InputError, decode_image, require, validate, identifier, number, items

WEB = ROOT / "web"
ASSETS = {"/":"index.html", "/app.js":"app.js", "/style.css":"style.css", "/scene.js":"scene.js",
          "/icons.js":"icons.js", "/logo.svg":"logo.svg"}
CONTENT = {".html":"text/html; charset=utf-8",".js":"text/javascript; charset=utf-8",
           ".css":"text/css; charset=utf-8",".svg":"image/svg+xml"}
MAX_BODY = 68*1024*1024
GENERATED = {"cloud":"Puffstar","nova":"Nova","vision":"Vision","directed":"Milo"}
SAMPLES = {"cloud":"AI 绘制 · 星背小云鲸","nova":"AI 关键帧 · 紫电喵","vision":"AI 拆图 · 阿梨","directed":"AI 编排 · 米洛","milo":"星际信使 · 米洛", **{k:v[1] for k,v in KENNEY.items()}, "drive":"蓝色巡逻车"}


def gif_file(req):
    frames = []
    for frame in items(req.get("frames"), 100, 2):
        im = decode_image(frame["image"])
        require(max(im.size)<=640 and (not frames or im.size==frames[0].size), "GIF 尺寸错误")
        frames.append(im.convert("RGB"))
    out = io.BytesIO()
    opts = {"loop":0} if req.get("loop") else {}
    frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:],
                   duration=int(number(req["interval"],20,1500)), disposal=2, **opts)
    return out.getvalue()


def operation(path, req):
    if path=="/api/init":
        from artroom import seeds
        return dict(project=seeds.actor() if req.get("creative") else example("milo"), models=DEFAULTS, available=status(), roles=TITLES,
                    examples=SAMPLES, moves=LABEL)
    if path=="/api/example":
        require(req.get("key") in tuple(SAMPLES), "无此示例")
        key = req["key"]
        if key in GENERATED:
            p=validate(json.loads((ROOT/"examples"/(GENERATED[key]+".mw.json")).read_text(encoding="utf8")))
            return dict(project=p, initial={"directed":"ai_19","vision":"wave"}.get(key,p["clips"][0]["name"]))
        return dict(project=example(key))
    if path=="/api/generate":
        if req.get("direction") and req.get("mode") in ("motion","keys","illustrate"):
            from artroom.production import run_task
            create=req["mode"]=="illustrate"
            job=dict(role="character" if create else "animator",scope="actor" if create else req["mode"],
                     prompt=req["prompt"],provider=req["provider"],modelName=req.get("model"),
                     direction=req["direction"],doc=req.get("project"),clipName=req["name"])
            fresh=run_task(job,req.get("confirmCloud") is True)
            info=fresh['info']
            result=dict(info=info,summary="角色原画" if create else "已追加动作",warnings=info.get("warnings",[]))
            if create:result["project"]=fresh["doc"]
            else:result["clip"]=fresh["doc"]["clips"][-1]
            return result
        return generate(req)
    if path=="/api/preset":
        require(req.get("move") in tuple(LABEL)[:-1], "无此动作")
        clip, warnings = compile_clip(validate(req["project"]), easy(req["move"], req["seconds"], req["side"],
                                      req["times"], req["power"], req["loop"]), identifier(req["name"]))
        return dict(clip=clip, warnings=warnings)
    if path=="/api/import":
        kind = req.get("kind")
        if kind=="images":
            return dict(project=aligned(req["files"]))
        if kind=="project":
            return dict(project=validate(req["project"]))
        data = base64.b64decode(req["data"], validate=True)
        if kind=="psd":
            p, n = psd(data)
            return dict(project=p, message=f"已导入可见像素层，略过 {n} 个非像素层。特殊混合、剪贴与蒙版请先栅格化")
        if kind=="zip":
            return dict(project=spine_zip(data))
    if path=="/api/pack":
        return package(req["project"], req.get("initial"))
    if path=="/api/gif":
        return gif_file(req)
    if path=="/api/ping":
        return dict(ok=True, available=status())
    if path=="/api/release":
        local.close()
        return dict(ok=True)
    raise InputError("未知操作")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False
    def __init__(self, port):
        super().__init__(("127.0.0.1", port), Handler)
        self.host = "127.0.0.1:"+str(self.server_port)
        self.origin = "http://"+self.host
        self.token = secrets.token_urlsafe(32)
        self.last = time.monotonic()
        self.workers = threading.BoundedSemaphore(3)
        self.model_lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    server_version = "MotionWeave"
    sys_version = ""

    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(50)

    def reply(self, value, status_code=200, mime=None):
        if not isinstance(value, bytes):
            value = dumps(value).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", mime or "application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(value)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        try:
            self.end_headers()
            self.wfile.write(value)
        except (ConnectionError, TimeoutError):
            pass

    def do_GET(self):
        path = urlsplit(self.path).path
        if self.headers.get("Host")!=self.server.host or path not in ASSETS:
            return self.reply({},404)
        file = WEB/ASSETS[path]
        data = file.read_bytes()
        if path=="/":
            data = data.replace(b"__MW_SESSION__", self.server.token.encode())
        self.reply(data,mime=CONTENT[file.suffix])

    def do_POST(self):
        srv = self.server
        if (self.headers.get("Host")!=srv.host or self.headers.get("Origin",srv.origin)!=srv.origin or
            not secrets.compare_digest(self.headers.get("X-MotionWeave","").encode(),srv.token.encode()) or
            self.headers.get_content_type()!="application/json"):
            return self.reply({"error":"访问被拒绝，请在本机重新打开编辑器"},403)
        path = self.path
        size = self.headers.get("Content-Length","")
        if not size.isdigit() or len(size)>9 or int(size)>MAX_BODY:
            return self.reply({"error":"请求超出 68 MB 限制"},413)
        srv.last = time.monotonic()
        if path=="/api/quit":
            self.reply(dict(ok=True))
            threading.Thread(target=srv.shutdown,daemon=True).start()
            return
        if not srv.workers.acquire(blocking=False):
            return self.reply({"error":"本地工作区繁忙，请稍后再试"},429)
        generation = path in ("/api/generate","/api/release")
        locked = False
        try:
            if generation:
                locked = srv.model_lock.acquire(blocking=False)
                require(locked, "上一条模型请求仍在运行，未重复调用")
            req = json.loads(self.rfile.read(int(size)).decode("utf-8"))
            require(isinstance(req,dict),"请求应为对象")
            data = operation(path,req)
            self.reply(data,mime={"/api/pack":"application/zip","/api/gif":"image/gif"}.get(path))
        except InputError as exc:
            self.reply({"error":str(exc)},400)
        except (TypeError,ValueError,KeyError,AttributeError,IndexError,OverflowError,RecursionError,zipfile.BadZipFile,binascii.Error):
            self.reply({"error":"文件、数值或模型输出不符合当前格式。请检查版本、字段和资源是否齐全"},400)
        except Exception as exc:
            self.reply({"error":f"本次操作未完成 ({type(exc).__name__})，请检查素材与安装目录"},500)
        finally:
            if locked:
                srv.model_lock.release()
            srv.last=time.monotonic()
            srv.workers.release()


def desktop(url):
    for base in ("ProgramFiles(x86)", "ProgramFiles","LOCALAPPDATA"):
        exe = Path(os.environ.get(base,""))/"Microsoft/Edge/Application/msedge.exe"
        if exe.is_file():
            try:
                subprocess.Popen([str(exe),"--app="+url,"--window-size=1540,960","--no-first-run"])
                return
            except OSError:
                pass
    webbrowser.open_new_tab(url)


def monitor(server, idle):
    while True:
        time.sleep(15)
        if server.model_lock.locked():
            continue
        now = time.monotonic()
        if local.process and now-local.last > 240:
            local.close()
        if idle and now-server.last > idle:
            server.shutdown()
            return


def main():
    parser=argparse.ArgumentParser(description="MotionWeave · AI 骨骼动画工作台")
    parser.add_argument("--port", type=int, default=17426, help="仅监听本机。0 自动分配端口")
    parser.add_argument("--no-browser", action="store_true", help="仅运行本地编辑服务，手动通过输出地址访问")
    args=parser.parse_args()
    if not 0<=args.port<=65535:
        parser.error("端口应为 0 至 65535")
    try:
        server=Server(args.port)
    except OSError:
        if args.no_browser:
            raise
        server=Server(0)
    if sys.stdout:
        print(server.origin+"/",flush=True)
    if not args.no_browser:
        desktop(server.origin+"/")
    threading.Thread(target=monitor, args=(server,0 if args.no_browser else 210), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        local.close()
        server.server_close()


if __name__=="__main__":
    main()
