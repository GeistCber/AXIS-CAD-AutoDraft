"""Non-driving feature relationships. Never count a group as a new dimension."""
from collections import defaultdict
import math


def relationships(data):
    links=[]
    faces=data["topology"]["faces"]
    by_wall=defaultdict(list)
    steps=[f for f in data["features"] if f.get("prism") and f["params"]["closed"]
           and f["type"] in ("异形型腔","矩形槽","矩形型腔","矩形凸台")]
    for f in steps:
        for i in f["faces"]:
            by_wall[i].append(f)
    for outer in steps:
        k=outer["axis"]
        a=outer["params"]
        support=[i for i in outer["faces"] if faces[i]["axis"]==k and faces[i]["type"]=="plane"]
        if len(support)!=1:
            continue
        neighbors={f["id"]:f for wall in faces[support[0]]["adj"] for f in by_wall[wall]}
        for inner in neighbors.values():
            b=inner["params"]
            if inner==outer or k!=inner["axis"] or a["sign"]!=b["sign"]:
                continue
            if (outer["type"]=="矩形凸台")!=(inner["type"]=="矩形凸台"):
                continue
            # The base of the nested feature must end precisely on the outer shelf.
            if abs(inner["position"][k]+b["depth"]*b["sign"]-outer["position"][k])>.001:
                continue
            if any(b["lo"][j]<=a["lo"][j]+.001 or b["hi"][j]>=a["hi"][j]-.001 for j in range(3) if j!=k):
                continue
            if outer["type"]=="矩形凸台":
                kind="多级凸台"
            else:
                kind="台阶槽" if "矩形槽" in (outer["type"],inner["type"]) else "台阶型腔"
            links.append(dict(type=kind,refs=[outer["id"],inner["id"]],axis=k,levels=[a["depth"],b["depth"]],
                              support=support[0],review="按连通端面、包含范围和轴向高差配对，复核加工用途"))
    for f in data["features"]:
        if f["type"]!="盲孔":
            continue
        p=f["params"]
        if p["dia"]<=3*p["length"]:
            continue
        # A full planar bottom separates a shallow recess from an open circular arc.
        adj={j for i in f["faces"] for j in faces[i]["adj"]}
        area=math.pi*(p["dia"]/2)**2
        bottom=next((j for j in sorted(adj) if faces[j]["type"]=="plane" and faces[j]["axis"]==f["axis"]
                     and abs(faces[j]["area"]-area)<max(.001,area*.0001)),None)
        if bottom is not None:
            links.append(dict(type="圆形型腔候选",refs=[f["id"]],axis=f["axis"],levels=[p["length"]],support=bottom,
                              review="有完整圆底且深径比较小，几何上也可能是盲孔"))
    for index,item in enumerate(links,1):
        item["id"]=f"C{index:04d}"
    return links
