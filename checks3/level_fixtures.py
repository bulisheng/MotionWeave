"""Unpack two native 3.1 exports into an empty, temporary test project only."""
import argparse,io,json,zipfile,shutil
from pathlib import Path
from studio.rig import ROOT
from toolkit import playtest,spineio
from artroom import seeds
from PIL import Image
import numpy as np

def seed(path):
    path.mkdir(parents=True)
    s=seeds.town()
    a=json.loads((ROOT/'samples/Adu/Adu.mw.json').read_text(encoding='utf8'))
    motion=spineio.import_zip((ROOT/'examples/Puffstar.zip').read_bytes(),quality=64,name="Puffstar")
    for name,hero,options in [('Rig',a,dict(clip="look",size=132,lift=26)),('Mesh',motion,dict(size=124,lift=14))]:
        p=playtest.create(s,hero,options)
        blob=playtest.package(p)
        (path/(name+'.zip')).write_bytes(blob)
        (path/(name+'.mwlevel.json')).write_text(json.dumps(p,ensure_ascii=False),encoding='utf8')
        preview=playtest.View(p)
        for i in range(5):preview.render(i/4)[0].save(path/(name+'-app-'+str(i)+'.png'))
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            assert z.testzip() is None
            for item in z.namelist():
                if not item.startswith(('Godot/','Unity/')):continue
                data=z.read(item)
                target=path/item
                assert target.resolve().is_relative_to(path.resolve())
                if name=='Mesh' and item=='Godot/Preview.tscn':target=path/'Godot/Mesh.tscn'
                if target.exists():assert target.read_bytes()==data,item
                else:
                    target.parent.mkdir(parents=True,exist_ok=True)
                    target.write_bytes(data)
    shutil.copyfile(ROOT/'checks3/route_probe.gd',path/'Godot/check.gd')
    (path/'Unity/Assets/Editor').mkdir()
    shutil.copyfile(ROOT/'checks3/RouteProbe.cs',path/'Unity/Assets/Editor/RouteProbe.cs')
    (path/'Unity/ProjectSettings').mkdir()
    (path/'Unity/Packages').mkdir()
    (path/'Unity/Packages/manifest.json').write_text(json.dumps({'dependencies':{'com.unity.modules.'+key:'1.0.0' for key in ['imageconversion','jsonserialize','physics2d']}}))

def compare(base,other):
    rows=[]
    for name in ("Rig","Mesh"):
        for i in range(5):
            def get(parent,key):
                return np.asarray(Image.open(parent/(name+'-'+key+'-'+str(i)+'.png')).convert("RGB"),dtype=np.float32)
            gd=get(base,'gd');cs=get(other,'cs');ui=get(base,'app')
            assert gd.shape==cs.shape==ui.shape==(820,1280,3)
            a=np.abs(gd-get(base,'blankgd')).max(axis=-1)>16
            b=np.abs(cs-get(other,'blankcs')).max(axis=-1)>16
            iou=float((a&b).sum()/(a|b).sum())
            delta=float(abs(gd-cs).mean())
            sim=float(abs(gd-ui).mean())
            print(name,i,round(delta,4),round(iou,5),round(sim,4),int(a.sum()),int(b.sum()),flush=True)
            rows.append(dict(kind=name,index=i,ioU=iou,engineMAE=delta,softwareMAE=sim,godotArea=int(a.sum()),unityArea=int(b.sum())))
    assert all(row['godotArea']>500 and row['unityArea']>500 and row['ioU']>.92 and row['engineMAE']<.55 and row['softwareMAE']<5 for row in rows)
    (other/'metrics.json').write_text(json.dumps(rows,indent=2),encoding='utf8')

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('folder',type=Path)
    cli.add_argument('--compare',action='store_true')
    args=cli.parse_args()
    first=args.folder/'rig22';second=args.folder/'rig6'
    if args.compare:
        compare(first,first);compare(first,second)
    else:
        seed(first)
        shutil.copytree(first/'Unity',second/'Unity')
        for path,ver in [(first,'2022.3.62f3c1'),(second,'6000.6.4f1')]:
            (path/'Unity/ProjectSettings/ProjectVersion.txt').write_text("m_EditorVersion: "+ver+"\n")
