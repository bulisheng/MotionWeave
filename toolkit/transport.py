"""MCP stdio transport for the same registry used by the CLI. No HTTP listener or shell tool."""
import base64
import json
import sys
from PIL import Image
from studio.rig import InputError,encode_png
from .service import TOOLS,execute,check
from .catalog import game_registry,response as scoped

GAME_TOOLS=game_registry(TOOLS)


VERSIONS=("2025-11-25","2025-06-18","2025-03-26","2024-11-05")
READ_ONLY={"mw_level_check","mw_design_guide","mw_status","mw_list","mw_inspect","mw_spine_clips","mw_compare","mw_map_check","mw_receipt","mw_roles","mw_task_plan","mw_reference_palette","mw_review","mw_actor_library","mw_contact"}


def public_error(exc):
    if isinstance(exc,InputError):return str(exc)
    if isinstance(exc,KeyError):return "缺少参数或素材引用，请检查输入结构"
    if isinstance(exc,(ValueError,TypeError,IndexError,OverflowError)):return "输入文件或参数格式无效"
    return "操作未完成，请检查工作区与输入资源 ("+type(exc).__name__+")"


def registry(game_only=False):
    return [dict(definition,annotations=dict(readOnlyHint=k in READ_ONLY,
                 destructiveHint=False,idempotentHint=k in READ_ONLY,openWorldHint=k in ('mw_animate','mw_generate','mw_surface_motion','mw_board_art','mw_role_task')))
            for k,definition in (GAME_TOOLS if game_only else TOOLS).items()]


def invoke(lib,tool,params,allow_cloud,game_only=False):
    try:
        if game_only:check(params,GAME_TOOLS[tool]["inputSchema"])
        result=execute(lib,tool,params,allow_cloud)
        if game_only:result=scoped(tool,result)
        content=[{"type":"text","text":json.dumps(result,ensure_ascii=False,separators=(',',':'))}]
        if tool=="mw_preview":
            with Image.open(lib.path("exports",result["file"])) as im:
                im.thumbnail((880,680),Image.Resampling.LANCZOS)
                content.append(dict(type="image",data=base64.b64encode(encode_png(im)).decode("ascii"),mimeType="image/png"))
        return dict(content=content,structuredContent=result,isError=False)
    except Exception as exc:
        return dict(content=[dict(type="text",text=public_error(exc))],isError=True)


def handle(packet,lib,allow_cloud=False,game_only=False):
    response={"jsonrpc":"2.0","id":packet.get("id") if type(packet) is dict else None}
    def error(code,desc):
        return {**response,"error":{"code":code,"message":desc}}
    if not isinstance(packet,dict) or packet.get("jsonrpc")!="2.0" or not isinstance(packet.get("method"),str):
        return error(-32600,"Invalid request")
    if "id" not in packet:return None
    method=packet["method"]
    args=packet.get("params",{})
    if not isinstance(args,dict):return error(-32602,"Expected object parameters")
    if method=="initialize":
        proposed=args.get("protocolVersion")
        result=dict(protocolVersion=proposed if proposed in VERSIONS else VERSIONS[0],
            capabilities={"tools":{"listChanged":False}},
            serverInfo={"name":"motionweave","version":"3.1.0","title":"MotionWeave AI Toolbox"},
            instructions="Use mw_status then mw_list. Tools only access the selected workspace. Save returns id and revision. Pass the latest revision as base. Read mw_receipt to confirm live view commands.")
    elif method=="ping":result={}
    elif method=="tools/list":result=dict(tools=registry(game_only))
    elif method=="tools/call":
        name=args.get('name')
        if not isinstance(name,str) or name not in (GAME_TOOLS if game_only else TOOLS):return error(-32602,"Unknown MotionWeave tool")
        result=invoke(lib,name,args.get("arguments",{}),allow_cloud,game_only)
    else:return error(-32601,"Method not found")
    return {**response,"result":result}


def serve(lib,allow_cloud=False,game_only=True):
    if sys.stdin is None or sys.stdout is None:
        raise InputError("请使用 mw.exe mcp 标准输入输出入口")
    inp,out=sys.stdin.buffer,sys.stdout.buffer
    while True:
        data=inp.readline(2_000_001)
        if not data:break
        try:
            if len(data)>2_000_000:
                while data and not data.endswith(b'\n'):data=inp.readline(2_000_001)
                raise ValueError()
            packet=json.loads(data.decode('utf-8'))
            result=handle(packet,lib,allow_cloud,game_only)
        except (ValueError,RecursionError):
            result={"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":"Invalid JSON line"}}
        if result is not None:
            serialized=json.dumps(result,ensure_ascii=False,allow_nan=False,separators=(',',':'))
            out.write(serialized.encode('utf8')+b'\n')
            out.flush()
