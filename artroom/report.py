"""Local proof packet. Contains images and explicitly named review fields, no cloud credentials."""
from PIL import Image
from studio.pack import dumps
from studio.rig import encode_png
from toolkit import board,service,world_export
from toolkit.library import KINDS
from . import quality,brief,drawing


def packet(p,clip=None):
    report=quality.audit(p,False,clip)
    source=quality.view_source(p)
    q=quality.signature_state(p)
    stamp={"draft":"待人工检查","changed":"已变更，需重审","revise":"需返修","approved":"已人工确认"}[q]
    kind=KINDS[p['format']]
    files={"review.json":dumps(report),"proof/subject.png":encode_png(source)}
    for side in (48,128,512):
        files[f"proof/scale-{side}.png"]=encode_png(quality.mini(source,side,border=round(side*.045)))
    files["proof/silhouette.png"]=encode_png(quality.mini(source,192,"#F2EAD9",True,12))
    if kind in ("character","surface"):
        for index,t in enumerate((0,.22,.45,.72,1.)):
            files[f"proof/pose-{index+1}.png"]=encode_png(service.preview(p,position=t,clip=clip))
    if kind=="board":
        for k in board.SIZES:files["proof/"+k+".png"]=encode_png(board.render(p,k,1,source).im)
    if kind=="map":files["proof/scene.png"]=encode_png(service.preview(p))
    if p.get("drawing") and (kind!="character" or p.get('artTag')==brief.digest({"bones":p["bones"],"parts":p["parts"]})):
        files["art/illustration.svg"]=drawing.render(p["drawing"],p["brief"],1024)[1]
    lines=[p["title"],"审核状态　"+stamp,"内容标识　"+report["hash"],""]
    if kind=="character":lines.append("采样片段　"+report["stats"]["selectedClip"])
    if p.get("brief"):
        d=p["brief"]
        files["direction.json"]=dumps(d)
        lines.extend(["项目　"+d["title"],"主体　"+d["subject"],"颜色　"+"  ".join(d["colors"]),
                      "设定　"+brief.cast(d)["name"]+" / "+brief.cast(d)["signature"],""])
    lines.extend([r["title"]+"　"+r["detail"]+" "+r["fix"] for r in report["rows"]])
    if p.get('signoff'):
        files["decision.json"]=dumps(p['signoff'])
        lines.extend(["","最近意见　"+p["signoff"]["note"]])
    lines.extend(["","这是内部审稿包，含项目设定与意见。未进行上传或外发。"])
    files["审稿记录.txt"]='\n'.join(lines)
    return world_export.zip_bytes(files)


def clean_package(doc):
    """Deliver only rendered assets and engine assets. Internal drafts are exported separately."""
    import io
    import zipfile
    from studio.rig import require
    require(doc['format']!=brief.FORMAT,"项目设定仅提供内部工程文件")
    contents,_=service.export_bytes(doc,"both")
    files={}
    with zipfile.ZipFile(io.BytesIO(contents)) as z:
        for path in z.namelist():
            if path.endswith((".mwboard.json",".mws.json",".mwmap.json",".mw.json","illustration.json")):continue
            if path in ("README.txt",):
                text=z.read(path).decode("utf-8")
                text=text.replace("Map.mwmap.json 可在工具中继续编辑。","").replace("导出包不含提示词和可继续编辑的 .mw.json 工程，编辑器内请另点“保存工程”。","")
                files[path]=text
            else:files[path]=z.read(path)
    files["delivery.json"]=dumps(dict(name=doc["name"],type=KINDS[doc["format"]],sourceDigest=quality.render_hash(doc),
                                      review=quality.signature_state(doc),files=sorted(files)))
    return world_export.zip_bytes(files)
