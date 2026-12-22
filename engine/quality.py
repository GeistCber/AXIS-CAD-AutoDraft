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


def inspect(book):
    data=book.data
    features={f["id"]:f for f in data["features"]}
    issues=[]
    plan={d["id"]:d for d in book.plan}
    def issue(level,code,message,d=None,page=None,fid=None):
        d=d or {}
        issues.append(dict(level=level,code=code,message=message,fid=fid or d.get("fid","F0001"),
                           id=d.get("id"),page=page or d.get("page"),location=d.get("location")))
    from .necessity import audit_inventory
    inventory=audit_inventory(book,issue)
    drawn=defaultdict(list)
    native=set()
    evidence=set()
    needs_review=set()
    hidden=set()
    missing=set()
    observed=set()
    for page_no,page in enumerate(book.pages,1):
        for d in page.dims:
            if d["value"]<=0 or not math.isfinite(d["value"]):
                issue("error","value","尺寸数值异常",d,page_no)
            info=plan.get(d["id"])
            refs=d.get("refs",[d["fid"]])
            if not refs or d["fid"]!=refs[0] or any(fid not in features for fid in refs):
                issue("error","link","尺寸与特征编号不一致",d,page_no)
            else:
                native.update(refs)
                group=d.get("group") or d.get("sectionGroup")
                if group:
                    actual={fid for fid in refs if features[fid].get("hole")}
                    record=next((g for g in book.groups if g["id"]==group),{})
                    expected=set(record.get("members",actual))
                    if not actual or actual!=expected or len(actual)!=record.get("count"):
                        issue("error","link","孔组与实际圆柱面关联不完整",d,page_no)
                        needs_review.update(refs)
            if info:
                if info["refs"]!=refs:
                    issue("error","link","视图与尺寸候选引用不符",d,page_no)
                for fid in info["refs"]:
                    drawn[fid].append(info["label"])
                if abs(info["value"]-d["value"])>.0002:
                    issue("error","measurement","图纸与候选值不符",d,page_no)
            if d.get("group") and d["kind"]=="diameter" and "PCD" not in d.get("prefix",""):
                for f in features.values():
                    if f.get("group")==d["group"]:
                        drawn[f["id"]].append("孔径")
            if d["id"] in observed:
                issue("duplicate","repeated","相同标注重复绘制",d,page_no)
            observed.add(d["id"])
        audit_page(page,page_no,issue)
    overview={d["id"]:d for d in book.dims}
    if any(f"P1N{i}" not in overview or abs(overview[f"P1N{i}"]["value"]-v)>.001
           for i,v in enumerate(data["size"],1)):
        issue("missing","overall","外形尺寸不足")
        missing.add("F0001")
    else:
        drawn["F0001"].append("三向外形")
    for d in book.overview:
        if d.get("hidden"):
            issue("hidden","hidden","手动隐藏 · "+d["label"],d)
            hidden.update(d["refs"])
    for r in book.rows:
        evidence.update((r["fid"],r["source"]))
        drawn[r["fid"]].append("坐标表")
        drawn[r["source"]].extend(["孔径","坐标表","孔段跨度"])
    for d in book.tabulated+book.covered:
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
        if d["need"] in ("key","form","manual"):
            issue("missing","deferred","未表达 · "+d["label"],d)
            missing.update(d["refs"])
        else:
            needs_review.update(d["refs"])
            issue("pending","unconfirmed" if d["need"]=="verify" else "auxiliary",
                  ("待核 · " if d["need"]=="verify" else "参考 · ")+d["label"],d)
    for d in book.plan:
        if d["id"] not in observed:
            issue("error","native","已排候选未生成原生尺寸",d)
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
                    drawn[fid].extend(drawn[owner["id"]])
                    if owner["id"] in missing:
                        missing.add(fid)
        labels=drawn[fid]
        if f.get("hole") and fid not in hidden:
            if not any("孔径" in x or "直径" in x for x in labels):
                issue("missing","hole","缺少孔径标注",fid=fid)
                missing.add(fid)
            if not any(x.startswith(("孔位","孔距","孔中心","阵列中心","等距","对称","坐标表")) or "等分" in x for x in labels):
                indices=((1,2),(0,2),(0,1))[f["axis"]]
                if any(abs(f["position"][k]-book.datum["origin"][k])>.001 for k in indices):
                    issue("missing","location","孔心位置需核对",fid=fid)
                    missing.add(fid)
            if f["type"] in ("盲孔","圆柱沉孔") and not any("深" in x for x in labels):
                if fid not in missing:
                    issue("missing","depth","孔深缺失",fid=fid)
                missing.add(fid)
        elif not labels and not f["review"] and fid not in missing and fid not in hidden and fid not in needs_review:
            missing.add(fid)
            issue("missing","feature",f["type"]+"缺少独立标注",fid=fid)
        if f.get("prism") and fid not in hidden and not all(any(role in x for x in labels) for role in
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
    codes=Counter(x["code"] for x in issues)
    counts=Counter(x["level"] for x in issues)
    states=Counter(f["status"] for f in features.values())
    completed=states["complete"]
    planned=len(book.expectedIds)
    pending=Counter(d["need"] for d in book.deferred)
    linked=Counter(p["source"] for d in book.covered for p in d["evidence"])
    by_need=Counter(d["need"] for items in (book.plan,book.tabulated,book.deferred,book.covered,book.suppressed) for d in items)
    summary=dict(features=len(features),required=sum(bool(drawn[k]) or k in missing for k in features),
                 complete=completed,missing=counts["missing"],duplicate=counts["duplicate"],reference=counts["chain"],
                 conflicts=counts["conflict"],review=counts["review"],errors=counts["error"],
                 leaders=codes["leader"],overlaps=codes["text"],outside=codes["outside"],merged=len(book.merged),
                 candidateTotal=planned,candidateDrawn=len(book.plan),tabulated=len(book.tabulated),
                 nativeTotal=len(book.dims),covered=len(book.covered),pending=len(book.deferred),
                 unconfirmed=pending["verify"],optional=pending["reference"],hidden=counts["hidden"],
                 unplacedRequired=codes["deferred"],tableOnly=states["tableOnly"],linkErrors=codes["link"],
                 coverage=round(100*len(book.plan)/planned,1) if planned else None,
                 result="需复核" if issues else "自动检查未发现异常")
    return dict(summary=summary,issues=issues,basis="附加入图率只计附加原生尺寸。孔表已载、表列测量、待核与隐藏分开核算。跨度不替代孔深。候选统计不能证明设计完整性。",
                inventory=inventory,featureStates=dict(states),priorities=dict(by_need),proofRows=dict(linked),
                codes=dict(codes),merged=book.merged)
