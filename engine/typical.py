"""Propose a typical contour without assuming repeated manufacturing requirements."""
import math
from collections import defaultdict
from .topology import AXES

def families(data):
    fs=data["topology"]["faces"]
    result=defaultdict(list)
    # An actual axis must be present. Neither equal projected digits nor a
    # rectangle's circumscribed circle alone establishes radial repetition.
    axes={}
    for p in fs:
        if p["type"]=="cylinder" and p["axis"] is not None and p["sweep"]>6.27:
            k=p["axis"]
            if k not in axes or p["radius"]>axes[k]["radius"]:axes[k]=p
    for f in data["features"]:
        k=f["axis"]
        if k not in axes or f["type"]!="斜面" or f.get("controlledByLoop") or f.get("boreFloor"):continue
        i,j=AXES[k]
        p=fs[f["faces"][0]]
        center=axes[k]["origin"]
        x,y=p["center"][i]-center[i],p["center"][j]-center[j]
        r=math.hypot(x,y)
        if r<.001:continue
        n=p["normal"]
        key=(k,round(p["area"],3),round(p["center"][k],3),round(r,3),
             round((x*n[i]+y*n[j])/r,4),round((x*n[j]-y*n[i])/r,4),
             tuple(sorted(fs[v]["type"] for v in p["adj"])))
        result[key].append((math.degrees(math.atan2(y,x))%360,f))
    for records in result.values():
        if len(records)<3:continue
        records.sort(key=lambda pair:pair[0])
        step=360/len(records)
        if any(abs((v-u)%360-step)>.0005 for (u,_),(v,_) in zip(records,records[1:]+records[:1])):continue
        ids=[f["id"] for _,f in records]
        for i,(_,f) in enumerate(records):
            f["typicalContour"]=dict(example=ids[0],members=ids,pitch=step,first=i==0,
                basis="面心、面积、法向、邻面类型与周期吻合，边界及公差需逐件确认")
