"""Supplementary ranking from the three actual rendered HLR projections."""
from collections import Counter
import math
from engine.topology import FRAMES


def raster(lines,size):
    # Compare geometric occupancy, not the number of tessellation vertices.
    occupied=set()
    w,h=size
    for polyline in lines:
        for a,b in zip(polyline,polyline[1:]):
            steps=min(96,1+int(max(abs(a[0]-b[0])/w,abs(a[1]-b[1])/h)*48))
            for i in range(steps+1):
                x,y=(round(48*((u+(v-u)*i/steps)/d+.5)) for u,v,d in zip(a,b,size))
                occupied.add((x,y))
    if not occupied:
        return set(),0.,0.
    mirror=max(sum((48-x,y) in occupied for x,y in occupied),sum((x,48-y) in occupied for x,y in occupied))
    return occupied,mirror/len(occupied),len(occupied)/2401


def review(data):
    basis=FRAMES[data["axis"]]
    axes={c["axis"][-1]:c for c in data["choices"]}
    supported=Counter(f["axis"] for f in data["features"] if not f["review"] and f["type"]!="外形")
    rows=[]
    grids=[]
    for key,k,sign in (("top",2,1),("front",1,-1),("side",0,1)):
        j=next(a for a in range(3) if basis[k][a])
        axis=("-" if basis[k][j]*sign<0 else "")+"XYZ"[j]
        ranking=axes[axis[-1]]
        size=[n for i,n in enumerate(data["size"]) if i!=k]
        shown,hidden=(data[key][name] for name in ("v","h"))
        grid,symmetry,density=raster(shown,size)
        grids.append(grid)
        free=1-min(1,density)
        visible=len(shown)/max(1,len(shown)+len(hidden))
        detail=supported[k]/max(1,sum(supported.values()))
        rows.append(dict(axis=axis,primary=ranking["score"],visible=len(shown),hidden=len(hidden),
                         symmetry=round(symmetry,3),free=round(free,3),supporting=supported[k],
                         score=ranking["score"]+.18*symmetry+.25*visible+.1*free+.2*detail))
    for index,r in enumerate(rows):
        a=grids[index]
        r["similarity"]=round(max(len(a&b)/max(1,len(a|b)) for j,b in enumerate(grids) if j!=index),3)
        r["score"]=round(r["score"]-.12*r["similarity"],4)
    rows.sort(key=lambda r:-r["score"])
    return rows

def recommend_paper(data):
    """Maximise usable scale up to 1:1, then minimise area. Preserve the title block."""
    from engine.presentation import PAPERS
    from engine.sheet import fit_scale,ratio
    w,h,d=data["size"]
    limit=min(143/w,146/h,57/d)
    selections=[]
    for name,(width,height) in PAPERS.items():
        for vertical in (False,True):
            a,b=(height,width) if vertical else (width,height)
            factor=min(a/420,b/297)
            # A dense detail sheet needs more than A4's reduced character height.
            if factor*3.45<2.8 and len(data["features"])>30:
                continue
            scale=fit_scale(factor*limit)
            selections.append((min(scale,1),-width*height,factor,name,vertical,scale))
    _,_,factor,paper,vertical,scale=max(selections)
    return dict(paper=paper,orientation="纵向" if vertical else "横向",scale=ratio(scale),
                height=round(3.45*factor,2))
