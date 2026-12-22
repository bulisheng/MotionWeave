"""Compare independent engine world matrices, editor data and foreground image masks."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np
from PIL import Image
from studio.rig import pose
TIMES = [0, .137, .25, .42, .5, .75, .917, 1]


def matrices(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    values = {tuple(r[:4]): list(map(float, r[4:])) for r in rows}
    assert len(values) == len(rows)
    return values


def expected(base):
    result = {}
    for path in base.glob("*.mw.json"):
        p = json.loads(path.read_text(encoding="utf-8"))
        for c in p["clips"]:
            for index, u in enumerate(TIMES):
                for bone, m in pose(p, c, c["duration"]*u).items():
                    if bone:
                        result[(p["name"], c["name"], str(index), bone)] = m
    return result


def compare_matrices(a, b):
    assert len(a) and a.keys() == b.keys(), "Unexpected samples"
    pos, linear = [], []
    for key in a:
        x, y = np.asarray(a[key]), np.asarray(b[key])
        pos.append(float(np.linalg.norm(x[4:]-y[4:])))
        linear.append(float(np.abs(x[:4]-y[:4]).max()))
    assert max(pos) < .01 and max(linear) < .0002, (max(pos), max(linear))
    return {"samples": len(pos), "max_position_px": max(pos), "mean_position_px": float(np.mean(pos)),
            "max_basis_error": max(linear)}


def render(path):
    rgb = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)
    assert rgb.shape == (512, 512, 3)
    mask = abs(rgb - rgb[0,0]).max(axis=2) > 16
    assert mask.sum() > 500 and not any(np.any(mask.take([0,-1], axis=i)) for i in [0,1]), path
    return rgb, mask


def compare_frames(d1, d2):
    scores = []
    names = sorted(f.name for f in d1.glob("*.png"))
    assert names and names == sorted(f.name for f in d2.glob("*.png"))
    for name in names:
        a, m = render(d1/name)
        b, n = render(d2/name)
        union = m | n
        iou = (m & n).sum()/union.sum()
        mae = float(abs(a[union]-b[union]).mean())
        scores.append(dict(frame=name, iou=round(float(iou), 6), mae=round(mae, 4)))
        assert iou > .98 and mae < 6, (name, iou, mae)
    for folder in (d1, d2):
        for img in folder.glob("*_0.png"):
            motion = abs(render(img)[0]-render(img.with_name(img.stem[:-1]+"3.png"))[0]).max(axis=2) > 16
            assert int(motion.sum()) > 300, img
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("--second", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    paths = [args.base/"godot_results", (args.second or args.base)/"unity_results"]
    gd, cs = [matrices(d/"poses.csv") for d in paths]
    ref = expected(args.base)
    report = {"rigs":len({k[0] for k in ref}), "animations":len({k[:2] for k in ref}),
              "fractions":TIMES, "godot":compare_matrices(gd, ref), "unity":compare_matrices(cs, ref),
              "cross":compare_matrices(gd, cs), "frames":compare_frames(*paths)}
    assert len(report["frames"])==27
    world_frames=[]
    for image in sorted((args.base/"GodotResults").glob("*.png")):
        gd_image=np.asarray(Image.open(image).convert("RGB"),dtype=float)
        other=(args.second or args.base)/"UnityResults"/image.name
        unity_image=np.asarray(Image.open(other).convert("RGB"),dtype=float)
        assert gd_image.shape==unity_image.shape==(820,1280,3)
        delta=float(np.abs(gd_image-unity_image).mean())
        assert delta<1.5,(delta,image)
        world_frames.append(dict(name=image.name,rgb_error=delta))
    assert len(world_frames)==3
    report["map"]=world_frames
    import math
    demo=[]
    report["townActors"]=[]
    for n in range(3):
        a,b=[np.asarray(Image.open(f/"town_frames"/(prefix+str(n)+".png")).convert("RGB"),dtype=float) for f,prefix in ((args.base,"gd-"),(args.second or args.base,"cs-"))]
        assert a.shape==b.shape==(820,1280,3)
        drift=float(np.abs(a-b).mean())
        assert drift<.32,drift
        demo.append(drift)
        left,right=[np.asarray(Image.open(f/"town_frames"/(prefix+str(n)+".png")).convert("RGB"),dtype=float)
                    for f,prefix in ((args.base,"base-gd-"),(args.second or args.base,"base-cs-"))]
        visible1=np.abs(a-left).max(axis=2)>16
        visible2=np.abs(b-right).max(axis=2)>16
        t=[0,2,5][n]
        dx,dy=55*math.sin(t*.55),22*math.sin(t*.8)
        for name,x,y,w,h in [
                ("Adu",297+t*120-dx*.7,240+math.sin(t*1.47)*23-dy*.7,117,215),
                ("QiaoBo",804-dx,432-dy,74,132),
                ("Muhe",603-dx,595-dy,82,139)]:
            ys=slice(max(0,round(y-h)),round(y+14))
            xs=slice(round(x-w),round(x+w))
            m,r=visible1[ys,xs],visible2[ys,xs]
            assert min(m.sum(),r.sum())>900,(name,m.sum(),r.sum())
            iou=float(np.sum(m&r)/np.sum(m|r))
            assert iou>.96,(name,iou)
            report["townActors"].append(dict(frame=n,role=name,godotArea=int(m.sum()),unityArea=int(r.sum()),iou=iou))
    report["town_rgb_mae"]=demo
    report["mean_iou"] = float(np.mean([f["iou"] for f in report["frames"]]))
    report["min_iou"] = min(f["iou"] for f in report["frames"])
    print({k:v for k,v in report.items() if k!="frames"}, "images", len(report["frames"]))
    if args.out:
        with args.out.open("x", encoding="utf-8") as f:
            json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
