"""Drawing origin candidates. The support and symmetry estimates are recommendations only."""
from .topology import vec
import math


def datums(data,options):
    topo=data["topology"]
    box=[-x/2 for x in data["size"]]
    features=data["features"]
    choices=[dict(key="corner",origin=box,name="左下后基准",reason="采用主视图外包下界，便于边距测量"),
             dict(key="center",origin=[0,0,0],name="包围中心",reason="三向外廓中点，适合对称尺寸")]
    if data["groups"]:
        best=max(data["groups"],key=lambda g:(g["count"],g["dia"]))
        xy=best["pattern"]["center"] if best.get("pattern") else min(best["pts"],key=lambda p:math.hypot(*p))
        choices.append(dict(key="hole",origin=[*xy,box[2]],name=best["label"]+" 孔系",
                            reason="主孔组的圆心或近中心孔，Z 保留外廓下界"))
    for k in range(3):
        planes=[f for f in topo["faces"] if f["type"]=="plane" and f["axis"]==k]
        for f in sorted(planes,key=lambda x:-x["area"]):
            p=list(box)
            p[k]=f["center"][k]
            choices.append(dict(key="P"+str(f["id"]),name=f"面 P{f['id']} · {'XYZ'[k]}",
                origin=p,reason=f"面面积 {f['area']:.2f} mm²，其余坐标使用外包下界"))
    for i in topo.get("straight",[]):
        a,b=(topo["points"][v] for v in topo["endpoints"][i])
        if math.dist(a,b)<.001:
            continue
        choices.append(dict(key="E"+str(i),name=f"边 E{i} · 起点",origin=min(a,b),
                       reason=f"直边长 {math.dist(a,b):.3f} mm，按 XYZ 字典序较小的端点定位"))
    best_plane=next((c for c in choices if c["key"].startswith("P") and c["name"].endswith("Z")),None)
    recommendation="corner"
    if any(f["type"] in ("轴段","轴肩") for f in features):
        recommendation="center"
    if options.get("method")=="symmetric":
        recommendation="center"
    key=options.get("datum","auto")
    if key=="custom":
        p=options.get("origin")
        if not isinstance(p,list) or len(p)!=3 or not all(type(n) in (float,int) and math.isfinite(n) and abs(n)<1e6 for n in p):
            raise ValueError("自定义原点需要三个有效毫米坐标")
        datum=dict(key=key,origin=vec(p),name="自定原点",reason="用户指定主视局部坐标")
    else:
        datum=next((d for d in choices if d["key"]==(recommendation if key=="auto" else key)),None)
        if datum is None:
            raise ValueError("该模型没有所选基准，请重新选择")
    return dict(**datum,choices=choices,recommended=recommendation,
                support=best_plane["name"] if best_plane else None)


def settings(options):
    if options is None:
        return {}
    if not isinstance(options,dict):
        raise ValueError("出图参数无效")
    for key,allowed in (("mode",("classic","standard","detail","compact")),
                        ("layout",("grouped","legacy")),
                        ("method",("baseline","chain","mixed","ordinate","symmetric")),
                        ("paper",("A4","A3","A2","A1")),("projection",("first","third")),
                        ("section",("auto","half","main","local"))):
        if key in options and options[key] not in allowed:
            raise ValueError("无效出图选项 "+key)
    if options.get("views") is not None and not isinstance(options["views"],list):
        raise ValueError("视图列表无效")
    if not isinstance(options.get("edits",{}),dict) or not isinstance(options.get("notes",{}),dict):
        raise ValueError("人工调整参数无效")
    return options
