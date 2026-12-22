"""Verify the exported 4.2 linear region subset through the two independent in-tool readers."""
import json,io,zipfile,argparse
from pathlib import Path
from toolkit import service
from studio import rig
import numpy as np
from toolkit.library import validated

def run(base):
    rows=[]
    for name in ("Adu","AduNight","AduSeal","Qiaobo","QiaoboNight","Muhe"):
        path=base/name/(name+'.zip')
        art=validated(json.loads(path.with_name(name+'.mw.json').read_text(encoding='utf8')))
        binary=path.read_bytes()
        with zipfile.ZipFile(io.BytesIO(binary)) as z:
            assert not z.testzip() and json.loads(z.read('delivery.json'))['review']=='draft'
            sample=json.loads(z.read('Spine42/'+art['name']+'.json'))
            assert sample['animations'] and sample["skeleton"]["spine"]=="4.2.22"
        b=service.from_file(path.name,binary,{'asRig':True})
        assert [x['name'] for x in b['clips']]==[x['name'] for x in art['clips']]
        assert len(b['parts'])==len(art['parts']) and len(b['bones'])==len(art['bones'])
        for left,right in zip(b["parts"],art["parts"]):
            assert left["id"]==right["id"]
            assert np.array_equal(np.asarray(rig.decode_image(left['image'])),np.asarray(rig.decode_image(right['image'])))
        peak=0;count=0
        for i,c in enumerate(art['clips']):
            dest=b['clips'][i]
            assert c['loop']==dest['loop'] and abs(c["duration"]-dest["duration"])<.001
            for n in range(33):
                t=n/32*c['duration']
                a=rig.pose(art,c,t)
                recovered=rig.pose(b,dest,t)
                for bone in a:
                    if not bone:continue
                    peak=max(peak,float(np.max(np.abs(np.array(a[bone])-np.array(recovered[bone])))))
                    count+=1
            mesh=service.from_file(path.name,binary,dict(samples=32,clip=c['name']))
            assert mesh['format']=="mw-surface-1" and abs(mesh['clip']['duration']-c['duration'])<.001
        assert peak<.015,(name,peak)
        row=dict(sample=name,version=sample['skeleton']['spine'],layers=len(b['parts']),bones=len(b['bones']),
                 clips=[k['name'] for k in b['clips']],sameBitmaps=True,meshReadable=True,matrices=count,peakElementDelta=peak)
        rows.append(row)
        print(name,len(art['clips']),count,peak,flush=True)
    return rows

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('report',type=Path)
    cli.add_argument('--samples',type=Path,default=rig.ROOT/'samples')
    args=cli.parse_args()
    data=run(args.samples)
    args.report.write_text(json.dumps(data,indent=2),encoding='utf8')
