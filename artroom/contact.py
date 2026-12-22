"""Measure or stabilize a chosen point of a rigid 2D attachment. Does not infer anatomy or solve IK."""
from copy import deepcopy
import math
from studio import rig
from studio.rig import require,number,identifier
from . import production
from toolkit.library import validated


def point(m,xy=(0,0)):
    a,b,c,d,x,y=m
    return a*xy[0]+c*xy[1]+x,b*xy[0]+d*xy[1]+y


def local(m,q,vector=False):
    a,b,c,d,x,y=m
    denom=a*d-b*c
    require(abs(denom)>1e-9,"参照变换退化，无法换算接触点")
    u,v=q if vector else (q[0]-x,q[1]-y)
    return (d*u-c*v)/denom,(a*v-b*u)/denom


class Probe:
    def __init__(self,doc,opts):
        from .actors import compatible
        require(doc.get("format")==rig.FORMAT,"接触检查需要可编辑的骨骼角色")
        if doc.get('brief'):compatible(doc,doc["brief"])
        self.doc=doc
        self.joint=opts['joint']
        self.relative=opts.get('relative') or ''
        self.offset=(number(opts.get('x',0),-2048,2048),number(opts.get('y',0),-2048,2048))
        self.t0=number(opts.get('start',0),0,1)
        self.t1=number(opts.get('end',1),0,1)
        require(self.t0<self.t1,"接触开始应早于结束")
        parents={v['id']:v['parent'] for v in doc['bones']}
        require(self.joint in parents and (not self.relative or self.relative in parents),"请选择现有的目标骨骼与参照骨骼")
        key=self.relative
        while key:
            require(key!=self.joint,"参照点不能在待检查骨骼或其子骨骼上")
            key=parents[key]
        self.parent=parents[self.joint]
        self.clip=next((c for c in doc["clips"] if c["name"]==opts["clip"]),None)
        require(self.clip,"指定动作不存在")
        self.duration=self.clip["duration"]
        at=rig.pose(doc,self.clip,self.t0*self.duration)
        self.at=local(at[self.relative],point(at[self.joint],self.offset))

    def error(self,time):
        mat=rig.pose(self.doc,self.clip,time)
        expected=point(mat[self.relative],self.at)
        actual=point(mat[self.joint],self.offset)
        delta=(expected[0]-actual[0],expected[1]-actual[1])
        return math.hypot(*delta),local(mat[self.parent],delta,True)

    def report(self):
        values=[]
        for i in range(98):
            time=self.duration*(self.t0+(self.t1-self.t0)*i/97)
            drift,_=self.error(time)
            values.append((drift,time))
        peak,t=max(values,key=lambda item:item[0])
        mean=math.sqrt(sum(d*d for d,_ in values)/len(values))
        return dict(joint=self.joint,relative=self.relative,clip=self.clip["name"],start=self.t0,end=self.t1,
                    samples=len(values),maxOffset=round(peak,5),peakSeconds=round(t,5),rms=round(mean,5),
                    offsets=[round(d,5) for d,_ in values],offset=list(self.offset))


def stabilize(doc,options):
    probe=Probe(doc,options)
    require(probe.t0==0 and probe.t1==1,"只支持整段固定。局部触地请看峰值时刻，回编辑器微调。")
    require(len(doc["clips"])<48,"片段数量已满")
    before=probe.report()
    require(before["maxOffset"]>.01,"轴心已经稳定，无需追加片段")
    q=deepcopy(doc)
    names={v['name'].lower() for v in q['clips']}
    stem=probe.clip["name"][:37]+"Pin"
    default=next(stem+str(i) for i in range(1,50) if (stem+str(i)).lower() not in names)
    key=identifier(options.get("clipName") or default)
    require(key.lower() not in names,"请为新动作起不同的名称")
    original=probe.clip['tracks'].get(probe.joint,[])
    times=sorted({*map(lambda e:e['t'],original),*[i/64*probe.duration for i in range(65)]})
    require(len(times)<=2000,"关键帧太多，请先分段")
    track=[]
    for time in times:
        frame={**rig.FIELDS,**rig.sample(original,time),"t":time}
        dx,dy=probe.error(time)[1]
        frame['x']+=dx;frame['y']+=dy
        track.append(frame)
    motion=deepcopy(probe.clip)
    motion.update(name=key,source="Local contact correction")
    motion.pop("prompt",None)
    motion['tracks'][probe.joint]=track
    q["clips"].append(motion)
    q=validated(q)
    after=Probe(q,dict(options,clip=key)).report()
    require(after["maxOffset"]<before["maxOffset"],"修正未改善偏移，请保持原动作并手动调整")
    require(q["bones"]==doc["bones"] and q["parts"]==doc["parts"] and q['clips'][:-1]==doc['clips'],"固定接触不得更改原动作或绑定")
    production.append_log(q,"animator","pin",probe.joint)
    return dict(doc=q,before=before,after=after)
