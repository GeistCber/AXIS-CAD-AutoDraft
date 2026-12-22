"""Read internal cylindrical faces in the chosen view. Keep ambiguous geometry as review items."""
import math
from collections import defaultdict
from itertools import pairwise

import numpy as np

TAU = math.tau


def pattern(points):
    if len(points) < 3:
        return None
    xy = np.array(points,dtype=float)
    center = xy.mean(axis=0)
    a = xy-center
    param, _, rank, _ = np.linalg.lstsq(np.column_stack((2*a,np.ones(len(a)))),
                                        np.sum(a*a,axis=1),rcond=None)
    if rank != 3:
        return None
    offsets = a-param[:2]
    radii = np.linalg.norm(offsets,axis=1)
    if np.ptp(radii) > .02 or np.mean(radii) < .01:
        return None
    angles = np.sort(np.arctan2(offsets[:,1],offsets[:,0]))
    steps = np.diff(np.r_[angles,angles[0]+TAU])*180/math.pi
    if min(steps) < .01:
        return None
    # Four planar corners define a circumcircle even for an ordinary mounting grid.
    if len(points)==4 and all(len(set(row))==2 for row in zip(*points)):
        return None
    step=360/len(points)
    start=float(np.min(np.degrees(angles)%360))
    return dict(center=(center+param[:2]).round(5).tolist(),diameter=round(2*np.mean(radii),4),
                start=round(start if start<step-.001 else 0,5),
                equal=bool(np.ptp(steps) < .05),pitch=round(360/len(points),4),
                minAngle=round(min(steps),3),maxAngle=round(max(steps),3))


def closed(parts):
    # Angular union in a shared frame prevents counting the same half-cylinder twice.
    intervals=[]
    for u,span in parts:
        u %= TAU
        intervals.append((u,min(u+span,TAU)))
        if u+span > TAU:
            intervals.append((0,u+span-TAU))
    end=0.
    for x,y in sorted(intervals):
        if x-end > .0001:
            return False
        end=max(end,y)
    return end >= TAU-.0001


def identify(faces):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder
    from OCP.TopAbs import TopAbs_REVERSED
    columns=defaultdict(list)
    off_axis=0
    for i,face in enumerate(faces):
        surf=BRepAdaptor_Surface(face)
        if face.Orientation()!=TopAbs_REVERSED or surf.GetType()!=GeomAbs_Cylinder:
            continue
        cyl=surf.Cylinder()
        d=cyl.Axis().Direction()
        start,stop=surf.FirstUParameter(),surf.LastUParameter()
        if abs(d.Z()) < 1-1e-8:
            if stop-start > 3.13:
                off_axis+=1
            continue
        x,y,z=cyl.Location().Coord()
        # Trimmed axial extrema, shared with topology.graph; UV parameter ranges
        # may extend beyond a crossing face on the underlying cylinder.
        from OCP.BRepBndLib import BRepBndLib
        from OCP.Bnd import Bnd_Box
        box=Bnd_Box()
        BRepBndLib.AddOptimal_s(face,box,False,False)
        low,high=[round(box.Get()[j],5) for j in (2,5)]
        vx=cyl.XAxis().Direction()
        ang=math.atan2(vx.Y(),vx.X()) + (start if d.Z()>0 else -stop)
        key=(round(x,4),round(y,4),round(2*cyl.Radius(),4))
        columns[key].append((low,high,ang,stop-start,i))

    sets=defaultdict(list)
    skipped=0
    for (x,y,dia),parts in columns.items():
        levels=sorted({val for a,b,*_ in parts for val in (a,b)})
        spans=[]
        for a,b in pairwise(levels):
            active=[p for p in parts if p[0]<=a and p[1]>=b]
            if not closed([(p[2],p[3]) for p in active]):
                continue
            ids={p[-1] for p in active}
            if spans and abs(a-spans[-1][1])<.0002:
                spans[-1][1]=b
                spans[-1][2].update(ids)
            else:
                spans.append([a,b,ids])
        if not spans:
            skipped+=1
        for a,b,ids in spans:
            if b-a >= .01:
                sets[(dia,round(a,3),round(b,3))].append((x,y,ids))

    items=[]
    for (dia,low,high),ls in sets.items():
        ordered=sorted(ls,key=lambda t:(t[0],t[1]))
        pts=[[x,y] for x,y,_ in ordered]
        pat=pattern(pts)
        items.append(dict(dia=dia,low=low,high=high,depth=round(high-low,4),
                          pts=pts,count=len(pts),pattern=pat,memberFaces=[sorted(p[2]) for p in ordered],
                          faces=sorted(set.union(*(p[2] for p in ls)))))
    items.sort(key=lambda h:(not(h["pattern"] and h["pattern"]["equal"]),-h["count"],-h["high"],-h["dia"]))
    for i,h in enumerate(items):
        h["id"]=i+1
        h["label"]=f"H{i+1:02d}"
    return items,off_axis,skipped
