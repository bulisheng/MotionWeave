"""MotionWeave 3.1 studio, command line and Model Context Protocol server."""
import argparse
import json
from pathlib import Path
import sys

from studio import models
from studio.rig import require
from toolkit.library import Library,LIMIT
from toolkit.service import TOOLS, execute, from_file
from toolkit.transport import serve, registry, public_error, GAME_TOOLS
from toolkit.catalog import response as visible_response


def configure():
    """Only use an explicit, trusted model directory or the installation itself."""
    import os
    base=Path(sys.executable).resolve().parent if getattr(sys,"frozen",False) else Path(__file__).resolve().parent
    chosen=os.environ.get("MW_MODEL_HOME")
    if chosen:
        configured=Path(chosen).expanduser()
        require(configured.is_absolute(),"MW_MODEL_HOME 需要明确指定可信的绝对目录")
        folders=[configured.resolve()]
    else:
        folders=[base]
        if getattr(sys,"frozen",False) and base.name=="Windows" and (base.parent/"使用说明.md").is_file():
            folders.append(base.parent)
    for home in folders:
        model=home/"models"/models.LOCAL.name
        server=home/"vendor/llama/llama-server.exe"
        if model.is_file() and server.is_file() and all(q.resolve().is_relative_to(home) for q in (model,server)):
            models.LOCAL,models.LLAMA=model,server
            return
    models.LOCAL=folders[0]/"models"/models.LOCAL.name
    models.LLAMA=folders[0]/"vendor/llama/llama-server.exe"


def parser():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root",type=Path,help="dedicated local workspace (projects, inbox, exports, commands)")
    cli.add_argument("--version",action="version",version="MotionWeave 3.1.0")
    commands=cli.add_subparsers(dest='command')
    window=commands.add_parser("studio",help="start the local desktop editor")
    window.add_argument("--port",type=int,default=17428)
    window.add_argument("--all-tools",action="store_true",help="also show the legacy art boards and non-game design tools")
    window.add_argument("--no-browser",action="store_true",help="serve only on 127.0.0.1")
    m=commands.add_parser("mcp",help="start an MCP server over stdin/stdout")
    m.add_argument("--allow-codex",action="store_true",help="allow explicitly requested Codex text generation via the existing CLI subscription")
    spec=commands.add_parser("tools",help="print tool definitions as JSON")
    spec.add_argument("tool",nargs="?",choices=list(TOOLS))
    call=commands.add_parser("call",help="invoke a registered tool")
    call.add_argument("tool",choices=list(TOOLS))
    for surface in (m,spec,call):
        surface.add_argument("--all-tools",action="store_true",help="show extended design and publishing tools")
    src=call.add_mutually_exclusive_group()
    src.add_argument("--json",dest="json_text",help="JSON object or - for stdin")
    src.add_argument("--args-file",type=Path,help="UTF-8 JSON arguments")
    call.add_argument("--allow-codex",action="store_true",help="allow this one explicit Codex call")
    upload=commands.add_parser("import",help="import a user-selected local project, PNG, PSD or Spine ZIP")
    upload.add_argument("input",type=Path)
    upload.add_argument("--clip")
    upload.add_argument("--samples",type=int,default=128)
    upload.add_argument("--pma",choices=['auto','yes','no'],default='auto')
    upload.add_argument("--once",action="store_true")
    upload.add_argument("--as-rig",action="store_true",help="recover all editable clips from a 4.2 linear region ZIP with images")
    return cli


def main():
    if sys.stdout:sys.stdout.reconfigure(encoding="utf-8")
    if sys.stderr:sys.stderr.reconfigure(encoding="utf-8")
    configure()
    args=parser().parse_args()
    if args.command=='tools':
        tools=TOOLS if args.all_tools else GAME_TOOLS
        print(json.dumps(tools.get(args.tool,TOOLS.get(args.tool)) if args.tool else registry(not args.all_tools),ensure_ascii=False,indent=2))
        return 0
    lib=Library(args.root)
    if args.command in (None,"studio"):
        from toolkit.hub import run
        run(lib,getattr(args,"port",17428),getattr(args,"no_browser",False),getattr(args,"all_tools",False))
        return 0
    if args.command=="mcp":
        serve(lib,args.allow_codex,not args.all_tools)
        return 0
    if args.command=="import":
        f=args.input.resolve(strict=True)
        require(f.is_file() and f.stat().st_size<=LIMIT,"文件过大或不存在")
        opts={"clip":args.clip,"samples":args.samples,"asRig":args.as_rig,"pma":{"auto":None,"yes":True,"no":False}[args.pma],"loop":not args.once}
        result=lib.save(from_file(f.name,f.read_bytes(),opts))
    else:
        raw=args.args_file.read_text(encoding="utf-8-sig") if args.args_file else args.json_text or '{}'
        if raw=='-':raw=sys.stdin.buffer.read(2000001).decode('utf8')
        require(len(raw)<=2000000,"参数过长")
        result=execute(lib,args.tool,json.loads(raw),args.allow_codex)
        if not args.all_tools:result=visible_response(args.tool,result)
    print(json.dumps(result,ensure_ascii=False))
    return 0


if __name__=="__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        if sys.stderr:
            print(json.dumps({"error":public_error(exc)},ensure_ascii=False),file=sys.stderr)
        else:
            from ctypes import windll
            windll.user32.MessageBoxW(0,public_error(exc),"MotionWeave",16)
        raise SystemExit(1)
