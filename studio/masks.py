"""Postprocess vision polygons entirely locally. Never infer hidden anatomy."""
import numpy as np
from PIL import Image, ImageDraw
from .rig import require

# Adjacent pixels before diagonals. Growing from real foreground keeps disconnected limbs separate.
NEIGHBORS = ((0,-1),(0,1),(-1,0),(1,0),(-1,-1),(-1,1),(1,-1),(1,1))


def propagate(labels, ys, xs, steps):
    h, w = labels.shape
    for _ in range(steps):
        if not ys.size:
            break
        # Parallel frontier, so labels travel exactly one pixel at each iteration.
        best = np.zeros(ys.size, dtype=labels.dtype)
        for dy, dx in NEIGHBORS:
            q = labels[(ys+dy).clip(0,h-1),(xs+dx).clip(0,w-1)]
            np.copyto(best,q,where=best==0)
        found = best!=0
        if not found.any():
            break
        labels[ys[found],xs[found]]=best[found]
        ys, xs = ys[~found], xs[~found]
    return ys, xs


def register(im, records):
    """Compare normalized polygon bounds to actual sprite alpha. Never use test landmarks here."""
    w,h = im.size
    alpha = im.getchannel("A").point(lambda v: 255 if v>=16 else 0)
    box = alpha.getbbox()
    if not box:
        return records
    pts = [point for _,_,points in records for point in points]
    ranges = [(min(x[i] for x in pts),max(x[i] for x in pts)) for i in (0,1)]
    axes = []
    for i,(lo,hi) in enumerate(ranges):
        scale = (box[i+2]-box[i])/max(1.0,hi-lo)
        offset = box[i]-lo*scale
        change = max(abs(box[i]-lo),abs(box[i+2]-hi))
        if .6<scale<1.6 and change>.03*(w,h)[i]:
            axes.append((scale,offset))
        else:
            axes.append((1.,0.))
    if axes==[(1.,0.),(1.,0.)]:
        return records
    fg = np.asarray(alpha)>0
    def score(rows):
        mask = Image.new("1", (w,h))
        draw = ImageDraw.Draw(mask)
        for _,_,polygon in rows:
            draw.polygon(polygon,fill=1)
        pred=np.asarray(mask,dtype=bool)
        return float((fg&pred).sum())/max(1,int((fg|pred).sum()))
    best, best_score = records, score(records)
    for use_x, use_y in [(True,False),(False,True),(True,True)]:
        sx,ox = axes[0] if use_x else (1.,0.)
        sy,oy = axes[1] if use_y else (1.,0.)
        def point(x,y):
            return max(0,min(w,x*sx+ox)),max(0,min(h,y*sy+oy))
        candidate = [(role,point(*pivot),[tuple(map(round,point(*v))) for v in outline])
                     for role,pivot,outline in records]
        quality = score(candidate)
        if quality > best_score+.012:
            best, best_score = candidate, quality
    return best


def visible_layers(im, records, padding=True):
    """Resolve shared boundaries front-to-back. Add overlap only under fully opaque front layers."""
    w, h = im.size
    data = np.asarray(im)
    alpha = data[:,:,3]
    fg = alpha>0
    require(fg.any(), "拆图需要可见像素")
    painted = Image.new("L", im.size, 0)
    pen = ImageDraw.Draw(painted)
    for idx, (_, _, polygon) in enumerate(records, 1):
        pen.polygon(polygon,fill=idx)
    labels = np.array(painted)
    labels[~fg]=0
    ys,xs = np.nonzero(fg & (labels==0))
    coverage=1-len(ys)/int(fg.sum())
    require(coverage>.3, "模型未覆盖主体，请使用单人透明图重试")
    ys,xs = propagate(labels,ys,xs,48)
    if len(ys):
        # Detached decorations: prefer the closest pivot when no path across alpha exists.
        dist=np.full(len(ys),np.inf)
        for i,(_,pivot,_) in enumerate(records,1):
            metric=(xs-pivot[0])**2+(ys-pivot[1])**2
            closer=metric<dist
            labels[ys[closer],xs[closer]]=i
            dist[closer]=metric[closer]
    size = max(1, min(24,round(min(im.size)*.042)))
    layers=[]
    for idx,(role,pivot,_) in enumerate(records,1):
        mask=labels==idx
        y,x=np.nonzero(mask)
        if not len(y):
            continue
        x0,y0=max(0,int(x.min())-size),max(0,int(y.min())-size)
        x1,y1=min(w,int(x.max())+1+size),min(h,int(y.max())+1+size)
        region = np.s_[y0:y1,x0:x1]
        section=data[region]
        support=mask[region]
        result=np.zeros_like(section)
        result[support]=section[support]
        if padding and idx<len(records):
            # Extend nearby colors behind the joint; never put extra pixels outside the silhouette.
            height,width=support.shape
            pixels=np.arange(1,height*width+1,dtype=np.int32).reshape(height,width)
            source=np.where(support & (section[:,:,3]==255),pixels,0)
            into=(labels[region]>idx)&(section[:,:,3]==255)
            # Arm pieces can pass far below the shoulder. Extend behind their pivots only,
            # so that a moving sleeve does not leave a rectangular patch on the torso.
            if role in ("body","head"):
                yy,xx=np.ogrid[y0:y1,x0:x1]
                for other,(label,(px0,py0),_) in enumerate(records,1):
                    if label.startswith(("arm","elbow","hand","ear")):
                        radius = .6 if role=="head" else 1.5
                        far=(xx-px0)**2+(yy-py0)**2 > (size*radius)**2
                        into[(labels[region]==other)&far]=False
            py,px=np.nonzero(into)
            propagate(source,py,px,size)
            fill=into & (source>0)
            result[fill]=section.reshape(-1,4)[source[fill]-1]
        layer=Image.fromarray(result)
        rect=layer.getbbox()
        if rect:
            layers.append((role,layer.crop(rect),x0+rect[0],y0+rect[1],pivot))
    return layers, round(coverage,4)
