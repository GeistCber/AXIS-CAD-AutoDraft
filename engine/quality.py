"""Audit the final paper primitives and their B-Rep witness inventory separately."""
from collections import defaultdict, Counter
from functools import lru_cache
from itertools import combinations, pairwise
import math
import os
from pathlib import Path


@lru_cache(1)
def metrics():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    fonts=Path(os.environ.get("WINDIR","."))/"Fonts"
    for key,file in (("AxisQA","Deng.ttf"),("AxisQABold","Dengb.ttf")):
        if not (fonts/file).exists():
            return None
        pdfmetrics.registerFont(TTFont(key,str(fonts/file)))
    return pdfmetrics


def text_box(obj):
    x,y,val,h,align,angle,strong=obj
    m=metrics()
    w=m.stringWidth(val,"AxisQABold" if strong else "AxisQA",h) if m else sum((1 if ord(c)>255 else .6)*h for c in val)
    dx={"middle":0,"start":w/2,"end":-w/2}[align]
    if angle==-90:
        w,h=h,w
        y-=dx
    else:
        x+=dx
    return (x-w/2-.24,y-h/2-.15,x+w/2+.24,y+h/2+.15)


def overlap(a,b):
    return a[0]<b[2] and a[2]>b[0] and a[1]<b[3] and a[3]>b[1]


def hits(a,b,box):
    low,high=0,1
    for k in (0,1):
        step=b[k]-a[k]
        if abs(step)<1e-7:
            if not box[k]<a[k]<box[k+2]:
                return False
        else:
            p=(box[k]-a[k])/step
            q=(box[k+2]-a[k])/step
            low=max(low,min(p,q))
            high=min(high,max(p,q))
            if high<low:
                return False
    return True


def cross(a,b,c,d):
    def side(a,b,p):
        return (b[0]-a[0])*(p[1]-a[1])-(p[0]-a[0])*(b[1]-a[1])
    return side(a,b,c)*side(a,b,d)<-1e-6 and side(c,d,a)*side(c,d,b)<-1e-6


def bounds(points):
    x,y=zip(*points)
    return min(x),min(y),max(x),max(y)


def audit_page(page,index,issue):
    owners={i:d for d in page.dims for i in range(d["start"],d["end"])}
    lines=[]
    arrows=[]
    outlines=defaultdict(list)
    texts=[]
    frames=[]
    for i,(kind,layer,value,_) in enumerate(page.objects):
        d=owners.get(i)
        if kind=="text":
            texts.append((d,text_box(value)))
        if d and kind=="fill" and len(value)==3:
            arrows.append((d,bounds(value)))
        if kind!="path":
            continue
        if layer=="LINE":
            for path in value:
                for a,b in pairwise(path):
                    for y in range(int(min(a[1],b[1])//10),int(max(a[1],b[1])//10)+1):
                        outlines[y].append((a,b))
        elif d:
            for p in value:
                for a,b in pairwise(p):
                    # Extension lines are permitted to cross each other.
                    measure=d["kind"]!="linear" or abs(a[int(not d["vertical"])]-b[int(not d["vertical"])])<1e-6
                    lines.append((d,a,b,measure))
        elif layer=="FRAME":
            frames.extend((a,b) for p in value for a,b in pairwise(p) if math.dist(a,b)>65)
    reported=set()
    def conflict(d,code,label,other=None):
        key=(code,d["id"],other["id"] if other else "")
        if key not in reported:
            reported.add(key)
            issue("conflict",code,label,d,index)
    for d,bb in texts:
        if not d:
            continue
        if bb[0]<8 or bb[1]<8 or bb[2]>412 or bb[3]>289:
            conflict(d,"outside","标注文字超出图框")
        if bb[3]>=258:
            conflict(d,"title","标注文字侵入标题栏")
        if any(hits(a,b,bb) for a,b in frames):
            conflict(d,"divider","标注跨越视图区边界")
        for y in range(int(bb[1]//10),int(bb[3]//10)+1):
            if any(hits(a,b,bb) for a,b in outlines[y]):
                conflict(d,"contour","标注文字压住轮廓")
                break
        for other,a,b,_ in lines:
            if other is not d and hits(a,b,bb):
                conflict(d,"lineText","文字与其他尺寸线或引线相交",other)
    for (d,a),(e,b) in combinations(texts,2):
        if (d or e) and d is not e and overlap(a,b):
            conflict(d or e,"text","标注文字重叠",e if d else None)
    for (d,a),(e,b) in combinations(arrows,2):
        if d is not e and overlap(a,b):
            conflict(d,"arrow","箭头范围重叠",e)
    for (d,a,b,m),(e,c,f,n) in combinations(lines,2):
        if d is e or not (m and n) or not cross(a,b,c,f):
            continue
        if d["kind"] in ("diameter","radius") and e["kind"] in ("diameter","radius"):
            conflict(d,"leader","引线交叉",e)
        else:
            conflict(d,"line","尺寸线相交",e)
    for d,a,b,_ in lines:
        if min(*a,*b)<8 or max(a[0],b[0])>412 or max(a[1],b[1])>289:
            conflict(d,"outside","尺寸线超出图框")
        if max(a[1],b[1])>258:
            conflict(d,"title","尺寸线侵入标题栏")


def role(d):
    # Evidence and engineering intent are independent dimensions. In particular,
    # a printed reference measurement does not become a required dimension.
    if d.get("hidden") or d.get("channel")=="hidden":
        return "hidden"
    if d.get("checkGeometry") or d.get("need")=="verify":
        return "verify"
    if d.get("reference") or d.get("need")=="reference" or d.get("category")=="参考":
        return "reference"
    return "required"


def reconcile(book,features,issue):
    """Compare the planning ledger with physical outputs, not just bucket lengths."""
    from .sheet import fmt
    from .schedule import identity
    from .topology import AXES
    from .register import measured
    native=Counter(d["id"] for page in book.pages for d in page.dims)
    expected=Counter(d["id"] for d in book.plan+book.overview if not d.get("hidden"))
    output=Counter(d["id"] for d in book.dims)
    for uid in sorted(native.keys()|expected.keys()|output.keys()):
        if native[uid]!=1 or expected[uid]!=1 or output[uid]!=1:
            issue("error","native","原生图元、尺寸记录与导出对象不一致 "+uid,{"id":uid})
    raw=Counter(getattr(book,"rawIds",book.expectedIds))
    merged=Counter(row["source"] for row in book.merged)
    remaining=Counter(book.expectedIds)
    if hasattr(book,"rawIds"):
        for uid in sorted(raw.keys()|merged.keys()|remaining.keys()):
            if raw[uid]!=1 or raw[uid]!=merged[uid]+remaining[uid]:
                issue("error","inventory","原始候选与合并去向不一致 "+uid,{"id":uid})
        targets={d["id"]:d for d in book.plan+book.tabulated+book.covered+book.deferred}
        for pair in book.merged:
            dest=targets.get(pair["target"])
            owner=features.get(pair.get("fid"),{})
            if (not dest or pair["source"]==pair["target"] or not owner or
                    owner["id"] not in dest["refs"] or pair.get("faces")!=owner["faces"] or
                    pair.get("targetFid")!=dest["fid"] or any(pair.get(k)!=dest[k] for k in
                    ("label","axis","kind","value")) or identity(pair)!=pair["source"]):
                issue("error","inventory","合并记录与目标或来源面不一致 "+pair["source"],dest or {"id":pair["source"]})

    # Check that the printed cells really exist on the named sheet.
    printed=defaultdict(list)
    cells=defaultdict(dict)
    groups={}
    for page_no,page in enumerate(book.pages,1):
        for i,(d,pending) in getattr(page,"register",{}).items():
            if pending:
                continue
            kind,_,value,_=page.objects[i]
            printed[d["id"]].append((page_no,value[2] if kind=="text" else None))
        for i,row,col in getattr(page,"cells",()):
            kind,_,value,_=page.objects[i]
            if kind=="text" and row:
                cells[(page_no,value[1])][col]=value[2]
        for g in page.groups:
            y=getattr(page,"groupRows",{}).get(g["id"])
            if y is not None:
                groups[(page_no,g["label"])]=(g,{val[0]:val[2] for kind,_,val,gid in page.objects
                      if kind=="text" and gid==g["id"] and val[1]==y})
    for uid in printed.keys()-{d["id"] for d in book.tabulated}:
        issue("error","inventory","尺寸表存在未登记项目 "+uid,{"id":uid})
    bad=set()
    for d in book.tabulated:
        expected_text=d["label"]+" "+fmt(d["value"])+("°" if d["kind"]=="angle" else "")
        if len(d["refs"])>1:
            expected_text+=" ×"+str(len(d["refs"]))
        if (printed[d["id"]]!=[(d.get("page"),expected_text)] or not d["refs"] or
                not all(fid in features for fid in d["refs"]) or
                not measured(d,features,book.data["topology"]["faces"])):
            issue("error","proof","表列值缺少几何或图纸证据",d)
            bad.add(d["id"])
    rows={}
    for r in book.rows:
        f=features.get(r["source"],{})
        key=(r["page"],r["group"]+"."+str(r["n"]))
        entry=cells.get((r["page"],r["location"][1]),{})
        fields=[key[1],r["source"],"XYZ"[r["axis"]]]+[fmt(r[k]) for k in ("x","y","dia","low","high","length")]
        ok=(key not in rows and f.get("hole") and f["axis"]==r["axis"] and
            entry==dict(enumerate(fields)) and abs(f["params"]["dia"]-r["dia"])<.001 and
            abs((r["high"]-r["low"])-r["length"])<.0002 and
            all(abs(f["position"][k]-book.datum["origin"][k]-r[name])<.001
                for k,name in zip(AXES[r["axis"]],("x","y"))) and
            all(abs(f["params"][end]-book.datum["origin"][r["axis"]]-r[name])<.0002
                for end,name in (("lo","low"),("hi","high"))))
        if ok:
            rows[key]=r
        else:
            issue("error","proof","孔位表行与几何或印刷内容不一致 "+key[1],r)
    if len(cells)!=len(book.rows):
        issue("error","inventory","孔位表实际行数与记录不一致")

    def matches(d,p):
        key=p.get("page"),p.get("row")
        fid=p.get("fid")
        f=features.get(fid,{})
        if p.get("source")=="孔位表":
            r=rows.get(key)
            if not r or r["source"]!=fid:
                return False
            col=p.get("column","length")
            if col=="length":
                return (d["label"]=="孔段跨度" and r["axis"]==d["axis"] and
                        abs(d["value"]-r[col])<.0002 and
                        all(abs(r[t]+book.datum["origin"][d["axis"]]-d[pos][d["axis"]])<.0002
                            for t,pos in (("low","a"),("high","b"))))
            if col=="dia":
                return (d["kind"]=="diameter" and d["label"] in ("侧孔孔径","孔段直径") and
                        abs(d["value"]-r[col])<.0002)
            return (col in ("x","y") and d["axis"] in (0,1,2) and d["label"]=="孔位 "+"XYZ"[d["axis"]] and
                    d["axis"]==AXES[r["axis"]][int(col=="y")] and abs(d["value"]-abs(r[col]))<.0002)
        g,printed_row=groups.get(key,({},{}))
        if not g or f.get("group")!=g["id"] or printed_row.get(11)!=g["label"]:
            return False
        if p.get("source")=="总图孔表":
            return (d["label"]=="孔段跨度" and f.get("hole") and f["axis"]==d["axis"] and
                    fid in g.get("members",[]) and abs(g["depth"]-d["value"])<.0002 and
                    abs(g["low"]-d["a"][2])<.0002 and abs(g["high"]-d["b"][2])<.0002 and
                    printed_row.get(72)==fmt(g["depth"]))
        pat=g.get("pattern") or {}
        return (p.get("source")=="总图角距与起角" and pat.get("equal") and "start" in pat and
                d["kind"]=="angle" and abs(d["value"]-pat["pitch"])<.0002 and
                abs(d.get("startAngle",math.inf)-pat["start"])<.0002 and
                printed_row.get(132)==fmt(pat["pitch"])+"° / "+fmt(pat["start"])+"°")
    for d in book.covered:
        proof=d.get("evidence",[])
        if (not proof or Counter(p.get("fid") for p in proof)!=Counter(d["refs"]) or
                not all(matches(d,p) for p in proof)):
            issue("error","proof","已有孔表未逐成员证明同一物理量",d)
            bad.add(d["id"])
    return bad,list(rows.values()),dict(raw=sum(raw.values()) if hasattr(book,"rawIds") else None,
                                        merged=sum(merged.values()),afterMerge=sum(remaining.values()),
                                        native=sum(native.values()),coordinateRows=len(rows))


def located(origin,center,dimensions,k):
    """A pitch alone does not anchor a row after the datum dimension is hidden."""
    reached=[origin]
    spans=[]
    for d in dimensions:
        if d["axis"]!=k:
            continue
        a,b=d["a"][k],d["b"][k]
        if d["label"].startswith("对称孔距") and abs((a+b)/2-origin)<.001:
            reached.extend((a,b))
        steps=d.get("count",1) if d["label"].startswith("等距") else 1
        if steps>1 and abs(abs(b-a)-steps*d["pitch"])>.001:
            continue
        spans.append([a+(b-a)*i/steps for i in range(steps+1)])
    while True:
        if any(abs(x-center)<.001 for x in reached):
            return True
        for j,points in enumerate(spans):
            if any(abs(x-y)<.001 for x in reached for y in points):
                reached.extend(spans.pop(j))
                break
        else:
            return False


def projection_matches(dimensions):
    """Same projected definition, possibly distinct controls in depth.

    Make one review link to the first item per additional match. Do not
    collapse IDs or change their engineering disposition based on a view.
    """
    from .planning import VIEWS
    seen={}
    for d in dimensions:
        if d.get("hidden") or d.get("view") not in VIEWS:
            continue
        def project(key):
            point=d.get(key)
            return tuple(round(point[k],5) for k in VIEWS[d["view"]]) if point is not None else ()
        key=(d["view"],d["kind"],d.get("axis"),round(d["value"],5),
             tuple(sorted((project("a"),project("b")))),project("center"))
        previous=seen.setdefault(key,d)
        if previous["id"]!=d["id"]:
            yield previous,d


def inspect(book):
    data=book.data
    features={f["id"]:f for f in data["features"]}
    issues=[]
    plan={d["id"]:d for d in book.plan}
    def issue(level,code,message,d=None,page=None,fid=None):
        d=d or {}
        mark=d.get("ledger",d)
        issues.append(dict(level=level,code=code,message=message,fid=fid or d.get("fid"),
                           id=d.get("id"),page=page or mark.get("page"),location=mark.get("location")))
    from .necessity import audit_inventory
    inventory=audit_inventory(book,issue)
    bad,verified_rows,ledger=reconcile(book,features,issue)
    candidates=book.plan+book.tabulated+book.covered+book.deferred+book.suppressed
    visible={d["id"]:d for d in book.plan+book.tabulated+book.covered+book.overview
             if d["id"] not in bad and not d.get("hidden")}
    for d in candidates+book.overview:
        refs=d["refs"]
        if not refs or d["fid"]!=refs[0] or len(set(refs))!=len(refs) or any(fid not in features for fid in refs):
            issue("error","link","候选主特征或关联成员无效",d)
            bad.add(d["id"])
        proof=d.get("witness",{})
        mapped=proof.get("byFeature",{})
        if (not proof.get("faces") or not set(refs)<=mapped.keys() or
                sorted({i for ids in mapped.values() for i in ids})!=proof.get("faces") or
                set(proof.get("members",()))!=mapped.keys() or
                any(fid not in features or (features[fid]["type"]!="外形" and
                    set(ids)!=set(features[fid]["faces"])) for fid,ids in mapped.items())):
            issue("error","link","尺寸与 B-Rep 支撑面记录不一致",d)
            bad.add(d["id"])
        for error in proof.get("issues",[]):
            issue("error","link",error,d)
            bad.add(d["id"])
        if d.get("reference") or d.get("need")=="reference":
            deps=d.get("derivedFrom",[])
            if not deps or d["id"] in deps or any(k not in visible or visible[k].get("reference") for k in deps):
                issue("review","dependency","参考量的推导尺寸未全部表达 · "+d["label"],d)
        if role(d)=="verify" and d["id"] in visible:
            issue("pending","verifyPrinted","已表达，仍需确认 · "+d["label"],d)
    drawn=defaultdict(list)
    positions=defaultdict(list)
    indexed=set()
    native=set()
    evidence=set()
    needs_review={fid for d in candidates+book.overview if d["id"] in bad or role(d)=="verify" for fid in d["refs"]}
    hidden=set()
    missing=set()
    observed=set()
    descriptions={d["id"]:d for d in book.overview+book.plan}
    for page_no,page in enumerate(book.pages,1):
        for d in page.dims:
            if d["value"]<=0 or not math.isfinite(d["value"]):
                issue("error","value","尺寸数值异常",d,page_no)
            info=plan.get(d["id"])
            expected=descriptions.get(d["id"])
            refs=d.get("refs",[d["fid"]])
            if (not refs or d["fid"]!=refs[0] or any(fid not in features for fid in refs) or
                    not expected or expected["refs"]!=refs or expected["fid"]!=d["fid"] or
                    expected.get("witness")!=d.get("witness")):
                issue("error","link","尺寸与特征编号不一致",d,page_no)
                needs_review.update(refs)
                bad.add(d["id"])
            else:
                if d["id"] not in bad:
                    native.update(refs)
                group=d.get("group") or d.get("sectionGroup")
                if group:
                    actual={fid for fid in refs if features[fid].get("hole")}
                    record=next((g for g in book.groups if g["id"]==group),{})
                    members=set(record.get("members",()))
                    if not actual or actual!=members or len(actual)!=record.get("count"):
                        issue("error","link","孔组与实际圆柱面关联不完整",d,page_no)
                        needs_review.update(refs)
                        bad.add(d["id"])
            if expected and (abs(expected["value"]-d["value"])>.0002 or expected["kind"]!=d["kind"]):
                issue("error","measurement","图纸与尺寸记录的量值或类型不符",d,page_no)
                bad.add(d["id"])
                needs_review.update(refs)
            if info and d["id"] not in bad:
                for fid in info["refs"]:
                    drawn[fid].append(info["label"])
                    if info["label"].startswith(("孔位","孔距","阵列中心","等距","对称孔距")):
                        positions[fid].append(info)
            if d["id"] not in bad and d.get("group") and d["kind"]=="diameter" and "PCD" not in d.get("prefix",""):
                for f in features.values():
                    if f.get("group")==d["group"]:
                        drawn[f["id"]].append("孔径")
            if d["id"] in observed:
                issue("duplicate","repeated","相同标注重复绘制",d,page_no)
            observed.add(d["id"])
        audit_page(page,page_no,issue)
    outline=next((f["id"] for f in features.values() if f["type"]=="外形"),None)
    overview={d["id"]:d for d in book.dims if d["id"] not in bad}
    for i,v in enumerate(data["size"],1):
        key=f"P1N{i}"
        if key not in overview or abs(overview[key]["value"]-v)>.001:
            issue("missing","overall","外形尺寸不足 "+"XYZ"[i-1],descriptions.get(key),fid=outline)
            missing.add(outline)
        elif outline:
            drawn[outline].append("外形 "+"XYZ"[i-1])
    for d in book.overview:
        if d.get("hidden"):
            issue("hidden","hidden","手动隐藏 · "+d["label"],d)
            hidden.update(d["refs"])
    from .topology import AXES
    for r in verified_rows:
        evidence.add(r["source"])
        if r["fid"]!=r["source"]:
            evidence.add(r["fid"])
            drawn[r["fid"]].append("坐标表")
        indexed.add(r["source"])
        drawn[r["source"]].extend(["孔径","坐标表","孔段跨度"])
    for d in book.tabulated+book.covered:
        if d["id"] in bad:
            continue
        evidence.update(d["refs"])
        if d["id"] in observed:
            issue("duplicate","repeated","表列与图面重复",d)
        observed.add(d["id"])
        for fid in d["refs"]:
            drawn[fid].append(d["label"])
    for d in book.suppressed:
        hidden.update(d["refs"])
        issue("hidden","hidden","手动隐藏 · "+d["label"],d)
    for d in book.deferred:
        if role(d)=="required":
            issue("missing","deferred","未表达 · "+d["label"],d)
            missing.update(d["refs"])
        else:
            needs_review.update(d["refs"])
            issue("pending","unconfirmed" if role(d)=="verify" else "auxiliary",
                  ("待核 · " if role(d)=="verify" else "参考 · ")+d["label"],d)
    for first,other in projection_matches(book.plan):
        issue("review","sameProjection",
              f'{other["fid"]} {other["label"]} 与 P{first["page"]} {first["fid"]} {first["label"]} '
              f'({first["id"]}) 定义点共投影，确认是否独立控制',other)
        needs_review.update(first["refs"]+other["refs"])
    for d in book.plan:
        if d.get("projectedRims") and d["projectedRims"]!=["visible","visible"]:
            window=d.get("sectionProof")
            where=(f"见 P{window['page']} {window['section']} 放大" if window else "请对照实体剖面")
            issue("review","rimVisibility",d["label"]+" · 端缘部分遮挡或未找到可见轮廓，"+where,d)
        if d["need"]=="verify":
            needs_review.update(d["refs"])
        if d.get("reference"):
            issue("chain","reference","可能闭合尺寸链，已列参考 · "+d["label"],d)
    for uid in book.ignored:
        issue("review","edit","未匹配到原几何的人工修改 "+uid)
    for f in features.values():
        fid=f["id"]
        if f["review"]:
            issue("review","uncertain",f["review"],fid=fid)
        if f.get("overlap"):
            drawn[fid].extend(x for owner in f["overlap"] for x in drawn[owner])
        group=f.get("group")
        if group and f.get("hole"):
            # A grouped location or table is shared by the individual cylindrical segments.
            for owner in features.values():
                if owner.get("group")==group and owner["type"]=="孔阵列":
                    drawn[fid].extend(x for x in drawn[owner["id"]] if x!="坐标表")
                    positions[fid].extend(positions[owner["id"]])
                    if owner["id"] in missing:
                        missing.add(fid)
        labels=drawn[fid]
        if f.get("hole"):
            if not any("孔径" in x or "直径" in x for x in labels):
                issue("missing","hole","缺少孔径标注",fid=fid)
                missing.add(fid)
            center=f["position"]
            record=next((g for g in book.groups if group and g["id"]==group),{})
            pattern=record.get("pattern")
            if pattern and pattern.get("equal") and record["count"]>=3:
                center=pattern["center"]
            absent=["XYZ"[k] for k in AXES[f["axis"]] if fid not in indexed and
                    not located(book.datum["origin"][k],center[k],positions[fid],k)]
            if absent:
                issue("missing","location","缺少孔心定位 "+" / ".join(absent),fid=fid)
                missing.add(fid)
            depth={"盲孔":"盲孔深","圆柱沉孔":"沉孔深"}.get(f["type"])
            if depth and (depth not in labels or not f.get("depthVerified")):
                issue("missing","depth",depth+"未明确，孔壁跨度不可替代",fid=fid)
                missing.add(fid)
        elif not labels and not f["review"] and fid not in missing and fid not in hidden and fid not in needs_review:
            missing.add(fid)
            issue("missing","feature",f["type"]+"缺少独立标注",fid=fid)
        if f.get("prism") and not all(any(role in x for x in labels) for role in
                ("长","厚" if f["type"]=="加强筋" else "宽","高" if f["type"]=="矩形凸台" else "深")):
            if fid not in missing:
                issue("missing","slot","局部结构缺少宽度或深度",fid=fid)
            missing.add(fid)
        # A feature described only by a table is never a completed native feature.
        f["status"]=("partial" if fid in missing else "hidden" if fid in hidden else
                     "review" if f["review"] or fid in needs_review else
                     "tableOnly" if fid in evidence and fid not in native else
                     "mixed" if fid in evidence else "complete" if fid in native else "indirect")
    if data.get("fallback"):
        issue("review","projection","精确投影越出实体边界，已改用网格消隐，请核对 "+" / ".join(data["fallback"]))
    if not data["section"]:
        issue("review","view","主断面为空，请调整方向")
    best=max(data["choices"],key=lambda x:x["positions"])
    if best["positions"]>len({tuple(p) for g in data["groups"] for p in g["pts"]}):
        issue("review","view","建议对照 "+best["axis"]+" 方向复查侧孔")
    from .admission import assess
    # Additional errors concern missing control evidence, independent of the candidate inventory.
    for p in assess(book)["blocks"]:
        if p["code"] not in ("noAudit","excluded") and not any(
                i["code"]==p["code"] and i["id"]==p["id"] and i["fid"]==p["fid"] for i in issues):
            issues.append(p)
    codes=Counter(x["code"] for x in issues)
    counts=Counter(x["level"] for x in issues)
    states=Counter(f["status"] for f in features.values())
    completed=states["complete"]
    planned=len(book.expectedIds)
    disposition={channel:dict(Counter(role(d) for d in items)) for channel,items in (
        ("native",book.plan),("covered",book.covered),("measured",book.tabulated),
        ("pending",book.deferred),("hidden",book.suppressed))}
    pending=Counter(role(d) for d in book.deferred)
    linked=Counter(p["source"] for d in book.covered for p in d.get("evidence",[]))
    by_need=Counter(d["need"] for d in candidates)
    overview_roles=Counter(role(d) for d in book.overview)
    verify_count=sum(v.get("verify",0) for v in disposition.values())
    native_refs=overview_roles["reference"]+disposition["native"].get("reference",0)
    invalid=codes["inventory"]+codes["native"]+codes["proof"]
    rate=round(100*len(book.plan)/planned,1) if planned and not counts["error"] else None
    summary=dict(features=len(features),required=sum(bool(drawn[k]) or k in missing for k in features),
                 complete=completed,missing=counts["missing"],duplicate=counts["duplicate"],reference=counts["chain"],
                 conflicts=counts["conflict"],review=counts["review"],errors=counts["error"],
                 projectionMatches=codes["sameProjection"],
                 leaders=codes["leader"],overlaps=codes["text"],outside=codes["outside"],merged=len(book.merged),
                 candidateTotal=planned,candidateDrawn=len(book.plan),tabulated=len(book.tabulated),
                 nativeTotal=len(book.dims),covered=len(book.covered),pending=len(book.deferred),
                 unconfirmed=pending["verify"],optional=pending["reference"],hidden=counts["hidden"],
                 hiddenCandidates=len(book.suppressed),hiddenNative=overview_roles["hidden"],
                 referenceNative=native_refs,verificationNeeded=verify_count,
                 inventoryErrors=invalid,proofErrors=codes["proof"],unplacedRequired=pending["required"],
                 tableOnly=states["tableOnly"],linkErrors=codes["link"],
                 coverage=rate,candidatePlacementRate=rate,manufacturingCoverage=None,
                 result="导出阻断" if counts["error"] else "需复核" if issues else "加工覆盖未评定")
    return dict(summary=summary,issues=issues,
                basis="附加入图率只计去重后候选中的原生项，含参考，不含总图。必要性为几何推荐。表列仅提供测量值，孔表证明相同物理量已记录，均不代表已生成原生尺寸。待核与参考为各载体子项。无独立签审清单，加工覆盖率未知。孔壁跨度不能证明加工孔深。",
                disposition=disposition,overviewRoles=dict(overview_roles),ledger=ledger,
                inventory=inventory,featureStates=dict(states),priorities=dict(by_need),proofRows=dict(linked),
                codes=dict(codes),merged=book.merged)
