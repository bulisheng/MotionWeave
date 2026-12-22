"""Build portable samples and isolated engine projects. No user project or installed editor is changed."""
from pathlib import Path
from copy import deepcopy
import argparse,zipfile,shutil,json
from studio.rig import ROOT
from studio.pack import dumps
from artroom import finishing,quality,report,drawing,brief,seeds
from toolkit.library import validated

def read_doc(f):
    return validated(json.loads(f.read_text(encoding='utf8')))

def samples(root):
    dst=root/'showcase'
    dst.mkdir(parents=True)
    images=root/'proofs'
    images.mkdir()
    logs={}
    def save(doc,key):
        folder=dst/key
        folder.mkdir()
        (folder/(key+".mw.json")).write_text(dumps(doc),encoding='utf8')
        (folder/(key+".zip")).write_bytes(report.clean_package(doc))
        q=quality.audit(doc,False)
        assert not q['errors'] and q['status']=='draft' and all(r['code']!='ref' for r in q['rows'])
        (folder/(key+".svg")).write_text(drawing.render(doc['drawing'],doc['brief'])[1],encoding='utf8')
        pic=quality.view_source(doc)
        pic.save(folder/'overview.png')
        logs[key]=dict(art=doc['artTag'],render=q['hash'],qa=q['stats'],layers=len(doc['parts']),bones=len(doc['bones']),clips=[v['name'] for v in doc['clips']])
        for mode,shade in [('dark','#17222D'),('light','#FAF7F0')]:
            quality.mini(pic,440,shade,border=24).save(images/(key+'-'+mode+'.png'))
        if key in ('Adu','Qiaobo'):
            (folder/'internal-review.zip').write_bytes(report.packet(doc))
            quality.mini(pic,48,doc["brief"]["colors"][0],border=2).save(folder/'icon48.png')
            quality.mini(pic,128,"#f3ebd6",True,6).save(folder/'silhouette.png')
            quality.mini(pic,48,"#f3ebd6",True,2).save(folder/'shape48.png')
            for clip in doc['clips']:
                shutil.copyfile(ROOT/'samples'/key/(clip["name"]+'.gif'),folder/(clip["name"]+'.gif'))
        print(key,doc['name'],q['status'],flush=True)
    for name in ('Adu','Qiaobo'):
        p=read_doc(ROOT/'samples'/name/(name+'.mw.json'))
        save(p,name)
        other,stats=finishing.adapt(p,'dark')
        save(other,name+'Night')
        logs[name+'Night']['correction']=stats
        if name=='Adu':
            sealed=finishing.recorded(p)['doc']
            real=deepcopy(sealed)
            for doc,label in [(p,'before'),(real,'after')]:
                import base64
                piece=next(l for l in doc["parts"] if l["id"]=="letter")
                (images/(label+'.png')).write_bytes(base64.b64decode(piece['image']))
            real.update(name="AduSeal",title="阿渡 · 封印")
            save(real,'AduSeal')
    muhe=seeds.actor('muhe')
    save(muhe,'Muhe')
    (images/'data.json').write_text(json.dumps(logs,indent=2,ensure_ascii=False),encoding="utf8")
    for ext in ('.zip','.mwmap.json','.png'):
        name="LanternTown"+ext
        shutil.copyfile(ROOT/'samples'/name,dst/name)
    return dst


def prepare(target,version,src):
    target.mkdir(parents=True,exist_ok=False)
    for name in ('LanternTown','Adu','Qiaobo','AduNight','QiaoboNight','AduSeal','Muhe'):
        srcpath=src if name=='LanternTown' else src/name
        if name!='LanternTown':
            doc=srcpath/(name+'.mw.json')
            shutil.copyfile(doc,target/doc.name)
        with zipfile.ZipFile(srcpath/(name+'.zip')) as archive:
            assert not archive.testzip()
            if name!='LanternTown':
                assert archive.read('Godot/project.godot').decode().count('default_clear_color')==1
                assert archive.read('Spine42/'+read_doc(doc)['name']+'.json')
            for file in archive.namelist():
                if not file.startswith(('Godot/','Unity/')):continue
                assert '..' not in Path(file).parts
                if (target/file).exists():
                    if file not in ('Godot/project.godot','Godot/Preview.tscn'):assert (target/file).read_bytes()==archive.read(file)
                else:archive.extract(file,target)
    u=target/'Unity'
    for folder in ["Assets/Editor","ProjectSettings","Packages"]:(u/folder).mkdir(parents=True,exist_ok=True)
    deps=['imageconversion','jsonserialize','physics2d']
    (u/"Packages/manifest.json").write_text(json.dumps({"dependencies":{"com.unity.modules."+m:"1.0.0" for m in deps}}))
    (u/"ProjectSettings/ProjectVersion.txt").write_text("m_EditorVersion: "+version+"\n")
    for path in ['checks2/MapCheck.cs','checks3/MotionVerification.cs']:shutil.copyfile(ROOT/path,u/'Assets/Editor'/Path(path).name)
    for path in ['checks3/engine.gd','checks2/map_check.gd','checks3/show.gd','checks3/post_town.gd','checks3/PostTown.tscn']:
        shutil.copyfile(ROOT/path,target/'Godot'/Path(path).name)
    (u/'Assets/WeaveTown').mkdir()
    shutil.copyfile(ROOT/'checks3/TownMotion.cs',u/'Assets/WeaveTown/TownMotion.cs')
    shutil.copyfile(ROOT/'checks3/TownExport.cs',u/'Assets/Editor/TownExport.cs')
    from PIL import Image,ImageDraw
    mat=Image.new("RGBA",(144,32))
    pen=ImageDraw.Draw(mat)
    for edge,alpha in [(0,34),(7,35),(16,60),(29,77)]:
        pen.ellipse((edge,edge//3,143-edge,31-edge//3),(12,29,31,alpha))
    mat.save(u/'Assets/WeaveTown/Footing.png')
    mat.save(target/'Godot/Footing.png')
    project=target/'Godot/project.godot'
    scene=project.read_text(encoding="utf8").replace("res://Preview.tscn","res://PostTown.tscn")
    project.write_text(scene,encoding='utf8')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--samples',type=Path)
    args=parser.parse_args()
    src=args.samples or samples(args.out)
    prepare(args.out/'rig22','2022.3.62f3c1',src)
    prepare(args.out/'rig6','6000.6.4f1',src)
