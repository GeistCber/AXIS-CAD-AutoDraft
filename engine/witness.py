"""Bind measurements to actual faces of the oriented B-Rep in millimetres.

Face numbers are zero-based mesh indices. A rim only exists when an OCCT
edge is shared with the cylinder. A trimmed axial limit is not a flat end.
"""
import math
from itertools import pairwise
from .topology import AXES, TOL


def section_traces(data, group):
    if group["count"]!=1 or math.dist(group["pts"][0],data["datum"])>TOL:
        return False
    for sign in (-1,1):
        x=group["pts"][0][0]+sign*group["dia"]/2
        if not any(abs(a[0]-x)<TOL and abs(b[0]-x)<TOL
                   and min(max(a[1],b[1]),group["high"])-max(min(a[1],b[1]),group["low"])>TOL
                   for path in data["section"] for a,b in pairwise(path)):
            return False
    return True


def limits(faces,k,size):
    result=[]
    for key,target in (("lo",-size/2),("hi",size/2)):
        supports=[p for p in faces if abs(p[key][k]-target)<TOL]
        planes=[p for p in supports if p["type"]=="plane" and p["axis"]==k]
        result.append([p["id"] for p in planes or supports])
    return result


def cylinder(f,parts,issues):
    """Verify cylindrical supports independently of their common axis."""
    k=f["axis"]
    o=f["position"]
    p=f["params"]
    label=f["id"]
    for wall in parts:
        if (wall["type"]!="cylinder" or wall["axis"]!=k or wall["inward"]!=bool(f.get("hole"))
             or abs(2*wall["radius"]-p["dia"])>TOL
             or any(abs(wall["origin"][a]-o[a])>TOL for a in AXES[k])
             or wall["hi"][k]<=p["lo"] or wall["lo"][k]>=p["hi"]):
            issues.append(label+" 的圆柱面与轴线、半径、方向或区间不符")
    if not f.get("splitWall") and any(abs(w[side][k]-p[side])>TOL for w in parts for side in ("lo","hi")):
        issues.append(label+" 的轴向边界不符")
    if abs(p["hi"]-p["lo"]-p["length"])>TOL:
        issues.append(label+" 的轴向跨度不符")


def axial_evidence(f,parts,fs):
    p=f["params"]
    k=f["axis"]
    contacts=[[],[]]
    planes=[set(),set()]
    for face in parts:
        for arc in face.get("rims",[]):
            neighbor=fs[arc["neighbor"]]
            if neighbor["id"] in f["faces"]:
                continue
            for end,z in enumerate((p["lo"],p["hi"])):
                if abs(arc["level"]-z)>TOL:
                    continue
                # The rim may continue into another cylinder/cone. Only a real
                # perpendicular plane belongs to the end-plane set.
                contacts[end].append([arc["edge"],neighbor["id"],neighbor["type"]])
                if neighbor["type"]=="plane" and neighbor["axis"]==k:
                    planes[end].add(neighbor["id"])
    return dict(axis=k,origin=f["position"],limits=[p["lo"],p["hi"]],
                ends=[sorted(side) for side in planes],rimContacts=contacts)


def check_candidate(d,f,parts,issues):
    """Check definition points in the model frame, not the plotted numbers."""
    from .schedule import identity
    if not all(k in d for k in ("fid","label","axis","kind","a","b")):
        issues.append("图面尺寸已失去模型定义点或候选记录")
        return
    if identity(d)!=d["id"]:
        issues.append("尺寸编号与几何定义不一致")
    a,b,k=d["a"],d["b"],d["axis"]
    j=f["axis"]
    p=f["params"]
    val=d["value"]
    name=d["label"]
    if k is not None and abs(abs(a[k]-b[k])-val)>TOL:
        issues.append("定义点轴向距离与尺寸值不符")
    if d["kind"]=="aligned" and abs(math.dist(a,b)-val)>TOL:
        issues.append("定义点间距与对齐尺寸不符")
    if f.get("profile"):
        if f["type"]=="等分球窝":
            if any(q["type"]!="sphere" or abs(q["radius"]*2-p["dia"])>TOL or
                    abs(math.dist(q["origin"],f["position"])*2-p["pcd"])>TOL for q in parts):
                issues.append("球面与球心分布圆不一致")
        elif f["type"]=="局部壁厚":
            if len(parts)!=2 or abs(math.dist(a,b)-p["distance"])>TOL or any(
                abs(abs(sum((a[t]-b[t])*s["normal"][t] for t in range(3)))-val)>TOL for s in parts):
                issues.append("法向厚度与两壁不符")
        elif d.get("supportArc") is not None:
            arc=next((s for s in parts if s["id"]==d["supportArc"]),None)
            if not arc or any(abs(arc["origin"][i]-a[i])>TOL for i in AXES[arc["axis"]]) or abs(arc["radius"]-val)>TOL:
                issues.append("槽底半径与实际圆弧不符")
        elif p.get("through") and not set(p["walls"]+p["ends"]).issubset(f["faces"]):
            issues.append("开口环缺少端面或槽壁")
        return
    if d["kind"] in ("diameter","radius"):
        radius=val/(2 if d["kind"]=="diameter" else 1)
        candidates=[s for s in parts if s["type"] in ("cylinder","cone") and s["axis"]==j
                    and all(abs(s["origin"][i]-a[i])<TOL for i in AXES[j])
                    and s["lo"][j]-TOL<=a[j]<=s["hi"][j]+TOL]
        if not any((s["type"]=="cylinder" and abs(s["radius"]-radius)<TOL) or
                   (s["type"]=="cone" and any(abs(r-radius)<TOL and abs(s[end][j]-a[j])<TOL
                                              for end,r in zip(("lo","hi"),s["radii"])))
                   for s in candidates) or abs(a[j]-b[j])>TOL or abs(math.dist(a,b)-radius)>TOL:
            issues.append("径向尺寸中心或半径未落在对应解析曲面上")
    if name in ("孔段跨度","孔段长","沉孔深","盲孔深","轴段长","外圆段长","凸台高度","锥段长度","倒角") or name.startswith("台阶 "):
        if k!=j or any(abs(z-p.get(t,math.inf))>TOL for z,t in zip(sorted((a[j],b[j])),("lo","hi"))):
            issues.append("轴向尺寸与所属特征的两端不符")
    if f.get("hole") and name.startswith("孔位 "):
        if k not in AXES[j] or abs(b[k]-f["position"][k])>TOL:
            issues.append("定位点与真实孔轴不符")
    if f["type"] in ("壁厚","轴肩"):
        if any(s["type"]!="cylinder" or s["axis"]!=j or any(abs(s["origin"][i]-f["position"][i])>TOL
               for i in AXES[j]) or not s["lo"][j]-TOL<=p["z"]<=s["hi"][j]+TOL for s in parts):
            issues.append("径向差值缺少同一截面上的同轴圆柱")
        elif (abs(max(s["radius"] for s in parts)-min(s["radius"] for s in parts)-val)>TOL
              or {s["inward"] for s in parts}!=({True,False} if f["type"]=="壁厚" else {False})):
            issues.append("壁厚或轴肩的内外柱面不符")
    if f["type"] in ("斜面","倒角") and "r0" not in p:
        face=parts[0]
        u,v=AXES[j]
        if face["type"]!="plane" or abs(face["normal"][j])>TOL:
            issues.append("斜面与投影方向不符")
        else:
            n=face.get("exactNormal",face["normal"])
            angle=math.degrees(math.atan2(abs(n[u]),abs(n[v])))
            if abs(val-(angle if d["kind"]=="angle" else face["hi"][u]-face["lo"][u]))>TOL:
                issues.append("斜面尺寸与平面法线或区间不符")
    if d.get("supportArc") is not None:
        arc=next((s for s in parts if s["id"]==d["supportArc"]),None)
        u,v=AXES[j]
        if (not arc or any(abs(a[i]-arc["origin"][i])>TOL for i in (u,v)) or
            abs(math.remainder(math.atan2(b[v]-a[v],b[u]-a[u])-arc["midAngle"],math.tau))>arc["sweep"]/2+TOL):
            issues.append("端弧中心或箭头不在指定修剪弧段")
    if f.get("prism"):
        base=[s for s in parts if s["type"]=="plane" and s["axis"]==j and s["lo"]==p["lo"] and s["hi"]==p["hi"]]
        if not base or any(s["id"] not in base[0]["adj"] for s in parts if s not in base):
            issues.append("棱柱轮廓与底面或邻接侧壁不符")
        elif k is not None and (name.endswith(("高","深")) and abs(p["depth"]-val)>TOL or
                          name.endswith(("长","宽","厚")) and abs(p["hi"][k]-p["lo"][k]-val)>TOL):
            issues.append("棱柱尺寸与支撑面不符")


def attach(book):
    fs=book.data["topology"]["faces"]
    features={f["id"]:f for f in book.data["features"]}
    groups={g["id"]:g for g in book.groups}
    extents=[limits(fs,k,v) for k,v in enumerate(book.data["size"])]
    native={d["id"]:d for d in book.dims}

    def resolve(d):
        refs=d.get("refs",[d.get("fid")])
        fid=d.get("fid")
        issues=[]
        mapped={}
        axes={}
        ends=[set(),set()]
        f=features.get(fid,{})
        k=d.get("outlineAxis",f.get("axis"))
        if not refs or refs[0]!=fid or len(set(refs))!=len(refs):
            issues.append("主特征与关联列表不一致或重复")
        active=list(refs)
        for key in refs:
            feat=features.get(key,{})
            if feat.get("type")=="孔阵列":
                rec=groups.get(feat.get("group"),{})
                for member in rec.get("members",[]):
                    if member not in active:
                        active.append(member)
        for key in active:
            feat=features.get(key)
            if not feat:
                issues.append("未找到对应特征 "+str(key))
                continue
            if feat["type"]=="外形":
                if "outlineAxis" not in d or k not in (0,1,2) or len(active)!=1:
                    issues.append("非外形尺寸禁止回退到整件")
                    continue
                if not all(extents[k]) or abs(d["value"]-book.data["size"][k])>TOL:
                    issues.append("外形极值与测量不符")
                for bucket,ids in zip(ends,extents[k]):
                    bucket.update(ids)
                mapped[key]=sorted(set().union(*extents[k]))
                continue
            ids=feat["faces"]
            if not ids or any(not 0<=i<len(fs) or fs[i]["id"]!=i for i in ids):
                issues.append(key+" 无有效 B-Rep 面")
                continue
            mapped[key]=sorted(set(ids))
            parts=[fs[i] for i in ids]
            if key==fid and d["id"].startswith("D"):
                check_candidate(d,feat,parts,issues)
            params=feat["params"]
            j=feat["axis"]
            if feat.get("hole") or feat["type"] in ("外圆","轴段","圆柱凸台"):
                cylinder(feat,parts,issues)
                axes[key]=axial_evidence(feat,parts,fs)
                rim=axes[key]["ends"]
                for bucket,side in zip(ends,rim):
                    bucket.update(side)
                if d.get("label") in ("沉孔深","盲孔深"):
                    depth=feat.get("depthFaces") or {}
                    if (not feat.get("depthVerified") or not all(rim) or
                            {depth.get("entry"),depth.get("bottom")}!=set().union(*rim)
                            or abs(d["value"]-params["length"])>TOL):
                        issues.append(key+" 孔深缺少独立孔口与底面证据")
            elif feat["type"]=="孔阵列":
                group=groups.get(feat.get("group"),{})
                if not group or set(group["faces"])!=set(ids) or len(group.get("members",[]))!=params["count"]:
                    issues.append(key+" 阵列与成员孔壁不符")
            elif "r0" in params:
                part=parts[0]
                if (part["type"]!="cone" or part["axis"]!=j or any(
                        abs(part["origin"][i]-feat["position"][i])>TOL for i in AXES[j]) or
                        any(abs(r-params[name])>TOL for r,name in zip(part["radii"],("r0","r1")))):
                    issues.append(key+" 锥面与轴线或端部半径不符")
                else:
                    axes[key]=axial_evidence(feat,parts,fs)
                    for bucket,side in zip(ends,axes[key]["ends"]):
                        bucket.update(side)
            elif feat["type"]=="台阶":
                for bucket,z in zip(ends,(params["lo"],params["hi"])):
                    candidates=[face["id"] for face in parts if face["type"]=="plane" and face["axis"]==j
                                and abs(face["center"][j]-z)<TOL]
                    if not candidates:
                        issues.append(key+" 台阶缺少对应端面")
                    bucket.update(candidates)
            elif feat["type"] in ("内圆角","外圆角"):
                if any(w["type"]!="cylinder" or w["axis"]!=j or abs(w["radius"]-params["R"])>TOL or
                       any(abs(w["origin"][i]-feat["position"][i])>TOL for i in AXES[j]) for w in parts):
                    issues.append(key+" 圆角与圆柱面不符")
        group=d.get("group") or d.get("sectionGroup")
        if group:
            g=groups.get(group)
            if (not g or any(len(g.get(field,[]))!=g["count"] for field in ("members","pts","memberFaces"))
                    or set(g["members"])!={i for i in refs if features.get(i,{}).get("hole")}):
                issues.append("孔组成员清单不完整")
            else:
                for member,point,ids in zip(g["members"],g["pts"],g["memberFaces"],strict=True):
                    hole=features.get(member,{})
                    hp=hole.get("params",{})
                    if (set(mapped.get(member,[]))!=set(ids) or not hole.get("hole") or
                            math.dist(hole["position"][:2],point)>TOL or abs(hp["dia"]-g["dia"])>TOL or
                            abs(hp["lo"]-g["low"])>TOL or abs(hp["hi"]-g["high"])>TOL):
                        issues.append(member+" 孔组成员与孔壁不符")
                pitch="PCD" in d.get("prefix","")
                if pitch:
                    pattern=g["pattern"]
                    if (not pattern or f.get("type")!="孔阵列" or abs(d["value"]-pattern["diameter"])>TOL
                            or any(abs(2*math.dist(x,pattern["center"])-d["value"])>.05 for x in g["pts"])):
                        issues.append("分度圆与阵列不符")
                elif not f.get("hole") or abs(d["value"]-g["dia"])>TOL:
                    issues.append("孔径与指定孔壁不符")
                if d.get("sectionGroup") and not section_traces(book.data,g):
                    issues.append("剖切面未同时切中两侧孔壁")
                if "center" in d and ((pitch and g["pattern"]) or (not pitch and f.get("hole"))):
                    x,y=d["center"]
                    center=g["pattern"]["center"] if pitch else f["position"][:2]
                    if math.dist(((x-111)/book.scale,(123-y)/book.scale),center)>TOL:
                        issues.append("引线与目标中心不符")
        dm=native.get(d["id"])
        if dm is not None and (dm["fid"]!=fid or dm.get("refs")!=refs or abs(dm["value"]-d["value"])>.0002):
            issues.append("原生对象和来源特征不一致")
        result=dict(faces=sorted(set().union(*mapped.values())),members=active,byFeature=mapped,
                    ends=[sorted(t) for t in ends],axes=axes,axis=k,issues=list(dict.fromkeys(issues)))
        if d.get("category")=="定位" or d.get("label","").startswith(("孔位 ","阵列中心")):
            result["datum"]={k:book.datum[k] for k in ("key","origin")}
        result["frame"]=dict(axis=book.data["axis"],origin=book.data["origin"],view=d.get("view"),page=d.get("page"))
        if "a" in d and "b" in d:
            result["points"]=[d["a"],d["b"]]
        if f.get("profile"):
            result["edges"]=f["params"].get("edges",f["params"].get("edgeIds",[]))
        return result

    records={}
    for name in ("overview","plan","tabulated","covered","deferred","suppressed"):
        for d in getattr(book,name,[]):
            d["witness"]=resolve(d)
            for key in ("projectedRims","sectionProof"):
                if key in d:
                    d["witness"][key]=d[key]
            records[d["id"]]=d
    for d in book.dims:
        src=records.get(d["id"])
        d["witness"]=resolve(d) if d.get("group") or not src else src["witness"]
        if src and d.get("group"):
            src["witness"]=d["witness"]
