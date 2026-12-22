"""Convert closed, unbranched section paths into an editable CAD hatch."""
from collections import defaultdict
import math


def loops(contours):
    def key(point):
        return tuple(round(v,4) for v in point)
    paths={}
    nodes=defaultdict(list)
    for i,curve in enumerate(contours):
        if len(curve)<2 or max(math.dist(curve[0],p) for p in curve)<.0001:
            continue
        paths[i]=curve
        for end in (curve[0],curve[-1]):
            nodes[key(end)].append(i)
    if any(len(v)!=2 for v in nodes.values()):
        return []
    rings=[]
    while paths:
        _,curve=paths.popitem()
        line=list(curve)
        while key(line[-1])!=key(line[0]):
            nxt=next((idx for idx in nodes[key(line[-1])] if idx in paths),None)
            if nxt is None:
                return []
            branch=paths.pop(nxt)
            if key(branch[0])!=key(line[-1]):
                branch=branch[::-1]
            line.extend(branch[1:])
        if len(line)<4:
            return []
        rings.append(line[:-1])
    return rings


def add_hatch(model,contours,pos,scale):
    rings=loops(contours)
    if not rings:
        return False
    entity=model.add_hatch(dxfattribs={"layer":"AX_HATCH"})
    entity.set_pattern_fill("ANSI31",color=256,scale=2.1/(3.175*scale),style=0)
    for ring in rings:
        entity.paths.add_polyline_path([pos(pt) for pt in ring],is_closed=True,flags=0)
    return True
