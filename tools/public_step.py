"""Local regression suite for downloaded mechanical STEP models. No live export is changed."""
from pathlib import Path
import argparse, csv, hashlib, itertools, json, os, re, shutil, subprocess, sys
import tempfile, time, zipfile
from xml.etree.ElementTree import parse

# Keep the batch within the available commit limit on a workstation running CAD.
for limit in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[limit]="1"
import ezdxf

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine.export import export
from engine.sheet import Sheet

ORIGINAL=ROOT/"out"/"public-step-20261222"
SRC=ORIGINAL/"sources"
BASE=ROOT/"out"/"public-step-r2"
CACHE=ROOT/".cache"/"public-models"
NIST="https://www.nist.gov/document/"
KI="https://gitlab.com/kicad/libraries/kicad-packages3D/-/raw/8.0.9/Heatsink.3dshapes/"
PW="https://www.partwork.ai/samples/"
PARTS={
    "FLANGE":("法兰板",PW+"flange-plate.step"),
    "ANGLE":("L 形支架",PW+"l-bracket.step"),
    "SHAFT":("带键槽阶梯轴",PW+"stepped-shaft-keyway.step"),
    "BUSH":("法兰衬套",PW+"flanged-bushing.step"),
    "CASE":("薄壁外壳",PW+"electronics-enclosure.step"),
    "CHANNEL":("折弯 U 形支架",PW+"formed-u-bracket.step"),
    "WELD":("焊接支架",PW+"welded-bracket.step"),
    "PLATE":("双通孔板","https://samplefiles-cdn.com/3d/step/sample-plate-with-holes.step"),
    "HS01":("三点固定散热器",KI+"Heatsink_125x35x50mm_3xFixationM3.step"),
    "HS02":("贴装散热器",KI+"Heatsink_AAVID_573300D00010G_TO-263.step"),
    "HS03":("HS-132 散热器",KI+"Heatsink_Stonecold_HS-132_32x14mm_2xFixation1.5mm.step")
}
def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()

def cases():
    SRC.mkdir(exist_ok=True,parents=True)
    for k,(title,url) in PARTS.items():
        if (SRC/(k+".step")).is_file():
            yield k,title,"AP214",url,url.rsplit("/",1)[-1]
    for name in ("nist-pmi-step-files","nist-d2mi-modelszip"):
        archive=CACHE/(name+".zip")
        if not archive.exists():
            # Allow a rerun using the extracted source and the recorded manifest.
            for src in sorted(SRC.glob("*.step")):
                record=ORIGINAL/"cases"/src.stem/"test.json"
                if not record.exists(): continue
                r=json.loads(record.read_bytes())
                if r["url"]!=NIST+name: continue
                if sha(src)!=r["sha256"]: raise ValueError(src.stem+" 样例内容已改动")
                yield src.stem,r["title"],r["format"],r["url"],r["member"]
            continue
        with zipfile.ZipFile(archive) as z:
            for item in z.infolist():
                entry=item.filename
                if not entry.lower().endswith(".stp") or item.file_size>64_000_000: continue
                short=entry.split("/")[-1]
                m=re.fullmatch(r"nist_(ctc|ftc|stc)_(\d\d)_asme1_([\w-]+)\.stp",short)
                if m:
                    kind,index,version=m.groups()
                    suffix,fmt=("T","AP242-TG") if version.endswith("-tg") else (
                        ("B","AP242-"+version.split("-")[1].upper()) if version.startswith("ap242") else (
                        ("P","AP203-PMI") if version=="ap203" else ("A","AP203")))
                    code=kind.upper()+index+"-"+suffix
                    title="NIST "+kind.upper()+" "+index
                else:
                    m=re.fullmatch(r"827-9999-(90[4-8])(?: rev c)?\.stp",short)
                    if not m: continue
                    code="BOX"+m[1]
                    title="箱体系列 "+m[1]
                    fmt="D2MI"
                path=SRC/(code+".step")
                raw=z.read(item)
                if not path.exists(): path.write_bytes(raw)
                if path.read_bytes()!=raw: raise ValueError(code+" 模型与下载版本不同")
                yield code,title,fmt,NIST+name,entry

def crossings(dims):
    def side(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    count=0
    for (a,b),(c,d) in itertools.combinations(dims,2):
        if side(a,b,c)*side(a,b,d)<-1e-7 and side(c,d,a)*side(c,d,b)<-1e-7:
            count+=1
    return count

def geometry(case,axis,*,fresh=False):
    code,title,fmt,url,member=case
    src=SRC/(code+".step")
    name=code if axis=="auto" else code+"-"+axis.replace("-","M")
    row=dict(id=name,source=code,title=title,format=fmt,url=url,member=member,sha256=sha(src),
             bytes=src.stat().st_size,request=axis,state="error")
    dest=BASE/"cases"/name
    dest.mkdir(parents=True,exist_ok=True)
    kernel=sha(ROOT/"engine"/"geometry.py")+sha(ROOT/"engine"/"features.py")
    work=CACHE/"model"/(row["sha256"][:20]+kernel[:6]+kernel[-6:]+axis)
    if fresh:
        work=Path(tempfile.mkdtemp(prefix="translate_",dir=CACHE))
    stamp=time.perf_counter()
    try:
        raw=src.read_bytes()
        assert b"ISO-10303-21;" in raw[:256] and b"END-ISO-10303-21;" in raw[-1024:]
        schema=re.search(rb"FILE_SCHEMA\s*\(\s*\(\s*'([^']+)'",raw,re.I)
        row["schema"]=schema[1].decode("ascii","replace")[:80] if schema else ""
        if fmt=="D2MI":
            for token,ap in (("CONFIG_CONTROL_DESIGN","AP203"),("AUTOMOTIVE_DESIGN","AP214"),("AP242","AP242"),("AP203","AP203")):
                if token in row["schema"]: row["format"]=ap
        if not (work/"part.json").is_file():
            proc=subprocess.run([sys.executable,"-m","engine.geometry",str(src),str(work),axis],
                cwd=ROOT,capture_output=True,timeout=210,creationflags=subprocess.CREATE_NO_WINDOW,
                env={**os.environ,"PYTHONUTF8":"1"})
            if proc.returncode:
                msg=proc.stderr.decode("utf8","replace").strip().splitlines()
                row["message"]=msg[-1] if msg else "worker "+str(proc.returncode)
                if "需要 1 个实体" in row["message"]: row["state"]="rejected"
                return row
        data=json.loads((work/"part.json").read_bytes())
        row.update({k:data[k] for k in ("axis","choices","faces","volume","size","triangles","off","partial","exact")})
        if axis=="auto":
            top=max(data["choices"],key=lambda c:(c["positions"],c["segments"],-c["thickness"]))
            assert top["axis"]==row["axis"]
            assert top["groups"]==len(data["groups"])
        else:
            assert row["axis"]==axis
        row["segments"]=len(data["section"])
        row["geometry_s"]=round(time.perf_counter()-stamp,2)
        assert data["volume"]>0 and data["top"]["v"] and data["front"]["v"]
        assert (work/"part.bin").stat().st_size>8 and data["triangles"]>0
        plain=Sheet(data,title,name,marked=False)
        assert len(plain.dims)==0
        sheet=Sheet(data,title,name)
        flags=[]
        row["identified"]=len(data["groups"])
        row["included"]=len(sheet.groups)
        row["groups"]=[{k:h[k] for k in ("label","dia","count","depth","pattern")} for h in data["groups"]]
        row["rows"]=sum(h["count"] for h in sheet.groups)
        row["dimensions"]=len(sheet.dims)
        row["scale"]=round(sheet.scale,6)
        row["flags"]=flags
        row["pages"]=len(sheet.pages)
        row["leaders"]=sum(d["kind"]=="diameter" for d in sheet.dims)
        assert row["identified"]==row["included"]
        assert [g["id"] for page in sheet.pages for g in page.groups]==[g["id"] for g in data["groups"]]
        for page in sheet.pages:
            assert sorted(d["group"] for d in page.dims if d["kind"]=="diameter" and d["prefix"]!="PCD ")==sorted(g["id"] for g in page.groups)
        if not len(sheet.groups): flags.append("无轴向孔组")
        if not data["section"]: flags.append("无断面")
        if any(h["pattern"] and h["count"]==3 for h in sheet.groups): flags.append("三点共圆")
        if any(h["pattern"] and not h["pattern"]["equal"] for h in sheet.groups): flags.append("非等分")
        row["cross"]=sum(crossings([pg.objects[d["start"]][2][0][:2] for d in pg.dims if d["kind"]=="diameter"])
                         for pg in sheet.pages)
        if row["cross"]: flags.append("引线交叉")
        if code=="PLATE":
            assert max(abs(a-b) for a,b in zip(data["size"],[80,50,10]))<1e-4
            assert abs(data["volume"]-35978.8)<.1
            assert [(g["count"],g["dia"],g["depth"]) for g in sheet.groups]==[(2,16,10)]
        export(sheet,dest)
        doc=ezdxf.readfile(dest/"sheet.dxf")
        audit=doc.audit()
        assert not audit.errors and not audit.fixes and doc.units==4
        dims=list(doc.modelspace().query("DIMENSION"))
        vals=[x.get_measurement() for x in dims]
        row["values"]=[round(x,6) for x in vals]
        row["entities"]=len(doc.modelspace())
        assert len(dims)==len(sheet.dims)>=3
        assert all("<>" in ent.dxf.text and ent.get_geometry_block() is not None for ent in dims)
        assert all(abs(v-d["value"])<.00011 for v,d in zip(vals,sheet.dims))
        assert all(abs(a-b)<.00011 for a,b in zip(vals[:3],data["size"]))
        with (dest/"holes.csv").open(encoding="utf-8-sig",newline="") as f:
            rows=list(csv.reader(f))[1:]
        assert len(rows)==row["rows"]
        for g in sheet.groups:
            assert sorted([float(r[3]),float(r[4]),float(r[5])] for r in rows if r[1]==g["label"])==sorted(
                [x,y,g["dia"]] for x,y in g["pts"])
        assert parse(dest/"sheet.svg").getroot().get("viewBox")==f"0 0 420 {305*len(sheet.pages)-8}"
        assert (dest/"sheet.pdf").read_bytes().startswith(b"%PDF")
        row["state"]="exported"
    except Exception as e:
        import traceback
        row["message"]=type(e).__name__+" "+str(e)[:170]+" @"+str(traceback.extract_tb(e.__traceback__)[-1].lineno)
    return row

def host(row,args):
    # A separate plug-in folder and scratch DWG per test keep out/latest.dxf
    # and the current AutoCAD desktop drawing out of the batch.
    name=row["id"]
    dest=BASE/"cases"/name
    work=Path(tempfile.mkdtemp(prefix="run_",dir=CACHE))
    blank=work/"blank.dwg"
    plugin=work/"bin"/"Release"/"Axis.AutoCAD.dll"
    bundle=work/"out"/"result"
    plugin.parent.mkdir(parents=True)
    bundle.mkdir(parents=True)
    try:
        shutil.copyfile(args.plugin,plugin)
        shutil.copyfile(args.template,blank)
        assert blank.resolve().parent==work.resolve() and not blank.samefile(args.template)
        for dx in [bundle/"sheet.dxf",bundle.parent/"latest.dxf"]:
            shutil.copyfile(dest/"sheet.dxf",dx)
        proof=dest/"sheet.ok"
        if proof.is_file():
            for folder in [bundle,bundle.parent]:
                (folder/"approved").mkdir(exist_ok=True)
                shutil.copyfile(proof,folder/"approved"/(sha(dest/"sheet.dxf")+".ok"))
        proc=subprocess.run([str(args.acad),"/i",str(blank),"/s",str(ROOT/"tools"/"host.scr"),"/l","en-US"],
                    cwd=work,capture_output=True,timeout=70,creationflags=subprocess.CREATE_NO_WINDOW,
                    env={**os.environ,"AXIS_DLL":plugin.as_posix(),"AXIS_TRACE_LEADERS":"1","AXIS_TRACE_BREP":"1"})
        if (work/"axis-native.tsv").exists():
            shutil.copyfile(work/"axis-native.tsv",dest/"import-native.tsv")
        log=proc.stdout.decode("utf-16le","replace").replace("\r","")
        brief=[s.strip().split(" file=")[0] for s in log.splitlines() if s.startswith("AXIS_")]
        row["log"]=[s for s in brief if not s.startswith(("AXIS_EDGE ","AXIS_LABEL "))]
        row["labelBounds"]=[(v[1],*map(float,v[2:])) for s in brief if s.startswith("AXIS_LABEL ") for v in [s.split()]]
        edges=[(int(i),[float(x),float(y)],[float(u),float(v)]) for i,x,y,u,v in
               re.findall(r"AXIS_EDGE (\d+) ([-.\d]+) ([-.\d]+) ([-.\d]+) ([-.\d]+)",log)]
        row["edges"]=edges
        assert {e[0] for e in edges}==set(range(row["leaders"])),(row["leaders"],len(edges))
        row["host_cross"]=sum(crossings([(a,b),(c,d)]) for (i,a,b),(j,c,d) in itertools.combinations(edges,2) if i!=j)
        assert not proc.returncode and "AXIS_ERROR" not in log and "AXIS_REVIEW_ERROR" not in log,brief[-2:]
        n=row["dimensions"]
        tests=[f"AXIS_IMPORTED entities={row['entities']} dimensions={n} mm",f"AXIS_GRAPHICS ready={n}/{n}",
               f"AXIS_REVIEW dimensions={n} skipped=0 symbols_invalid=0",f"AXIS_CHECK dimensions={n} ",
               f"AXIS_DWG_REOPENED dimensions={n} mm"]
        at=[log.index(t) for t in tests]
        assert at==sorted(at)
        got=[float(s) for s in re.search(r"measured_mm=\[([^\]]+)\]",log)[1].split(",")]
        assert len(got)==n
        error=max(abs(a-b) for a,b in zip(sorted(got),sorted(row["values"])))
        row.update(measured=got,max_error=round(error,7))
        assert error<.00011,error
        dwg=bundle/"sheet.dwg"
        with dwg.open("rb") as f: assert f.read(6)==b"AC1032"
        shutil.copyfile(dwg,dest/"sheet.dwg")
        row["state"]="passed"
    except Exception as e:
        row.update(state="host_error",message=type(e).__name__+" "+str(e)[:190])
    return row

def run():
    global BASE
    p=argparse.ArgumentParser()
    p.add_argument("--acad",type=Path,default=Path(os.environ.get("AutoCADDir",Path(os.environ.get("ProgramW6432","."))/"Autodesk/AutoCAD 2023"))/"accoreconsole.exe")
    p.add_argument("--template",type=Path,default=Path.home()/"AppData/Local/Autodesk/AutoCAD 2023/R24.2/chs/Template/acadiso.dwt")
    p.add_argument("--only",nargs="*")
    p.add_argument("--axis",choices=["auto","X","-X","Y","-Y","Z","-Z"],default="auto")
    p.add_argument("--geometry-only",action="store_true")
    p.add_argument("--fresh",action="store_true",help="Recompute projections directly from STEP")
    p.add_argument("--batch",choices=["public-step-r2","public-step-r3"],default=BASE.name)
    p.add_argument("--plugin",type=Path,default=ROOT/"bin"/"Release"/"Axis.AutoCAD.dll")
    args=p.parse_args()
    BASE=ROOT/"out"/args.batch
    if not __debug__: raise RuntimeError("Validation requires assertions")
    CACHE.mkdir(parents=True,exist_ok=True)
    live=ROOT/"out/latest.dxf"
    before=sha(live) if live.exists() else None
    template=sha(args.template) if not args.geometry_only else None
    inputs=[c for c in cases() if not args.only or c[0] in args.only]
    if args.only and set(args.only)-{c[0] for c in inputs}:
        p.error("Missing sample(s): "+str(sorted(set(args.only)-{c[0] for c in inputs})))
    assert inputs and len(inputs)==len(set(c[0] for c in inputs))
    print(len(inputs),"input(s)",args.axis,flush=True)
    def save(row):
        path=BASE/"cases"/row["id"]/"test.json"
        if path.exists():
            old=json.loads(path.read_bytes())
            if old["sha256"]==row["sha256"]:
                prior=old.get("previous",[])
                if old["state"] not in ("passed","exported"):
                    prior.append({k:old[k] for k in ("state","message","log") if k in old})
                if prior: row["previous"]=prior
        path.write_bytes(json.dumps(row,ensure_ascii=False,indent=2).encode())
        print(row["id"],row["state"],row.get("dimensions","-"),row.get("identified","-"),row.get("message",""),flush=True)
    for case in inputs:
        row=geometry(case,args.axis,fresh=args.fresh)
        if row["state"]=="exported" and not args.geometry_only:
            row=host(row,args)
        save(row)
    assert (sha(live) if live.exists() else None)==before
    if template: assert sha(args.template)==template
    print("Active pointer and source template unchanged.")

if __name__=="__main__":
    run()
