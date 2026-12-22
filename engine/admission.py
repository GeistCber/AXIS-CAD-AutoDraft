"""Only a reviewed, read-back-verified package may become the AutoCAD target."""
import hashlib,json,math
from pathlib import Path

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def assess(book):
    quality=book.quality
    data=book.data
    problems=[]
    def stop(code,message,d=None,fid=None,group="geometry"):
        d=d or {}
        problems.append(dict(level="error",code=code,message=message,domain=group,
            fid=fid or d.get("fid"),id=d.get("id"),page=d.get("page",1),location=d.get("location")))
    if not book.marked or not quality:
        stop("noAudit","当前模式未进行工程检查，请切换标准标注",group="content")
    for r in quality.get("issues",[]):
        if r["level"]=="error" or (r["level"]=="missing" and r["code"] in ("overall","hole","depth","prism")):
            problems.append(dict(r,domain="geometry" if r["level"]=="error" else "content"))
        elif r["level"]=="conflict" and r["code"] in ("outside","border","title","text","textOverlap"):
            problems.append(dict(r,domain="layout"))
    if len(book.groups)!=len(data["groups"]):
        stop("excluded","孔组未全部选入，请恢复全部孔组",group="content")
    if data.get("missingMesh"):stop("mesh","存在无网格的实体面，请修复模型再分析")
    if not data.get("exact",False) or data.get("timedOut"):stop("approx","仅有近似投影，请改向或简化后重新分析")
    if data.get("fallback"):stop("fallback","视向发生精确消隐降级，请调整方向")
    for view in ("top","front","side"):
        if not data[view]["v"]:stop("view",view+" 缺少可见轮廓")
    for f in data["features"]:
        if f.get("unresolvedLoop"):
            stop("loop","未解释的贯通内轮廓，核对开口两端",fid=f["id"],group="content")
    drawn={d["id"] for d in book.dims}
    for d in getattr(book,"suppressed",[])+[d for d in getattr(book,"overview",[]) if d.get("hidden")]:
        if not d.get("reference"):
            stop("hiddenControl","已隐藏 "+d["label"]+"，恢复后重新检查",d,group="content")
    for d in book.plan:
        if d["id"] not in drawn or d.get("witness",{}).get("issues") or not d.get("witness",{}).get("faces"):
            stop("unproved","缺少图面对象或有效测量面",d)
    for d in [*book.tabulated,*getattr(book,"deferred",[])]:
        if d.get("reserve") or d.get("control") and d.get("typical",True):
            stop("profile","需在图面表达 "+d["label"],d,group="content")
    for f in data["features"]:
        if f.get("profile") and not any(f["id"] in d["refs"] for d in book.plan+book.tabulated):
            stop("profileAbsent",f["type"]+" 未提供尺寸证据",fid=f["id"],group="content")
    if getattr(book,"ignored",[]):stop("staleEdit","存在失效的人工选择，请复核或清除",group="content")
    counts=quality.get("summary",{})
    return dict(status="blocked" if problems else "review",blocks=problems,manufacturingCoverage=None,
                domains={key:sum(p["domain"]==key for p in problems) for key in ("geometry","content","layout")},
                pending=counts.get("verificationNeeded",0),layoutWarnings=counts.get("conflicts",0),
                format="待导出回读",model=data.get("sourceHash"))

def validate(book,folder):
    import ezdxf
    from .cadlinks import proof
    folder=Path(folder)
    doc=ezdxf.readfile(folder/"sheet.dxf")
    dims=list(doc.modelspace().query("DIMENSION"))
    if len(dims)!=len(book.dims) or doc.units!=4:raise ValueError("DXF 数量或单位不符")
    for ent,d in zip(dims,book.dims):
        measurement=ent.get_measurement()
        if ent.dimtype==6:measurement=abs(measurement[int(d["vertical"])])
        if (ent.dxf.layer!="AX_DIM" or ent.get_geometry_block() is None or not math.isfinite(measurement)
            or abs(measurement-d["value"])>.0002 or ent.get_xdata("AXIS")[0].value!=d["id"]
            or "".join(t.value for t in ent.get_xdata("AXIS_BREP"))!=proof(d)):
            raise ValueError("DXF 回读不符 "+d["id"])
    pdf=(folder/"sheet.pdf").read_bytes()
    if not pdf.startswith(b"%PDF") or b"%%EOF" not in pdf[-1024:]:raise ValueError("PDF 不完整")
    return sha(folder/"sheet.dxf")

def receipt(book,folder,revision="batch"):
    verdict=assess(book)
    h=validate(book,folder)
    verdict.update(format="回读通过",sha256=h,revision=revision,kind="工程审阅稿")
    (folder/"decision.json").write_text(json.dumps(verdict,ensure_ascii=False,indent=2),encoding="utf8")
    if not verdict["blocks"]:
        (folder/"sheet.ok").write_text("AXIS-REVIEW-1 "+h+" "+str(verdict["model"])+" "+revision+
            " review="+str(verdict["pending"])+" conflicts="+str(verdict["layoutWarnings"]),encoding="ascii")
    return verdict
