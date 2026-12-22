"""Check the projected support of axial measurements. Only an actual OCCT
section segment can be highlighted. Enlargements carry no new dimension."""
from itertools import pairwise
import math

from .planning import VIEWS
from .sheet import fmt, fit_scale, ratio


def check(book):
    features={f["id"]:f for f in book.data["features"]}
    cache={}
    for d in book.plan:
        if d["label"] not in ("锥段长度","外圆段长","轴段长","孔段长","沉孔深","盲孔深"):
            continue
        k=d["axis"]
        f=features[d["fid"]]
        axes=VIEWS[d["view"]]
        if k not in axes or k!=f["axis"]:
            continue
        i=axes.index(k)
        j=axes[1-i]
        params=f["params"]
        radius=max(params.get("r0",0),params.get("r1",0),params.get("dia",0)/2)
        if radius<=0:
            continue
        key=d["view"],i
        if key not in cache:
            levels={}
            for layer in ("v","h"):
                for path in book.data[key[0]][layer]:
                    for a,b in pairwise(path):
                        if abs(a[i]-b[i])<.0001:
                            lo,hi=sorted((a[1-i],b[1-i]))
                            levels.setdefault(round(a[i],3),[]).append((a[i],lo,hi,layer))
            cache[key]=levels
        visible=[]
        for end in (d["a"][k],d["b"][k]):
            center=f["position"][j]
            lines=[layer for offset in (-.001,0,.001)
                   for x,lo,hi,layer in cache[key].get(round(end+offset,3),[])
                   if abs(x-end)<.0002 and min(hi,center+radius)-max(lo,center-radius)>.0001]
            visible.append("visible" if "v" in lines else "hidden" if "h" in lines else "unknown")
        # A line at the right station can be coincident with another edge.
        # These states describe HLR evidence only, not proof of ownership.
        d["projectedRims"]=visible


def crossing(book,cuts):
    features={f["id"]:f for f in book.data["features"]}
    for d in book.plan:
        if d["label"]!="锥段长度" or d.get("projectedRims")==["visible","visible"]:
            continue
        f=features[d["fid"]]
        k=f["axis"]
        p=f["params"]
        if k not in (0,1) or f["review"] or len(d["refs"])!=1:
            continue
        for cut in cuts:
            if cut["axis"]!=1-k or abs(cut["offset"]-f["position"][1-k])>.0001:
                continue
            a=(p["lo"],f["position"][2]+p["r0"])
            b=(p["hi"],f["position"][2]+p["r1"])
            if any(min(math.dist(a,u)+math.dist(b,v),math.dist(a,v)+math.dist(b,u))<.0002
                   for line in cut["lines"] for u,v in pairwise(line)):
                yield d,cut,a,b
                break


def windows(book,pg,cuts,x,top,height):
    """Reuse the orientation summary slot, with scale and source on each crop."""
    from .projections import clip
    if height<82 or not book.grouped:
        return False
    items=sorted(crossing(book,cuts),key=lambda t:t[2])[:3]
    if not items:
        return False
    pg.text(x-91,top+9,"轴向端缘复核    /    局部放大",4,"INK",bold=True)
    pg.text(x+91,top+9,"主视 "+book.data["axis"]+"   ·   "+book.data["partType"],3.2,"NOTE","end")
    w=188/len(items)
    h=height-49
    for i,(d,cut,a,b) in enumerate(items):
        cx=x-94+w*(i+.5)
        cy=top+25+h/2
        scale=fit_scale(min((w-16)/max(.01,abs(a[0]-b[0])),(h-10)/max(.01,abs(a[1]-b[1])),50))
        mx,my=(a[0]+b[0])/2,(a[1]+b[1])/2
        def point(u,v):
            return cx+(u-mx)*scale,cy-(v-my)*scale
        u,v=point(*a),point(*b)
        def flip(lines):
            for line in lines:
                yield [(y,x0) for x0,y in line]
        lines=clip(cut["lines"],mx-(w-10)/scale/2,mx+(w-10)/scale/2)
        lines=flip(clip(flip(lines),my-h/scale/2,my+h/scale/2))
        pg.box(cx-w/2+2,top+22,w-4,h+6)
        pg.text(cx,top+17,d["fid"]+"   ·   "+cut["label"]+"    "+ratio(scale*pg.factor),3.2,"INK","middle",bold=True)
        pg.add("path","LINE",[[point(*q) for q in line] for line in lines])
        pg.line("DIM",u,v)
        for q in (u,v):
            pg.add("circle","CUT",(*q,1.15))
        pg.text(cx,top+height-14,f"P{d['page']}    {d['label']}  {fmt(d['value'])} mm",3.3,"DIM","middle",bold=True)
        d["sectionProof"]=dict(section=cut["label"],page=len(book.pages),ends=[a,b],location=[cx,cy],
                               axis=cut["axis"],offset=cut["offset"],ratio=scale*pg.factor)
    pg.text(x-91,top+height-6,"橙圈为实体断面上同一锥段的两端。放大仅供定位，请按来源页原生尺寸复核。",3,"NOTE")
    return True
