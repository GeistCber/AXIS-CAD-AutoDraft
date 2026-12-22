"""Verify the dimension graphics on reopening DWG copies in AutoCAD 2023."""
import argparse, json, os, re, shutil, subprocess, tempfile, itertools
from pathlib import Path
if __package__:
    from .public_step import ROOT,sha,crossings
else:
    from public_step import ROOT,sha,crossings

def inspect(path, ref, acad, plugin):
    with tempfile.TemporaryDirectory(dir=ROOT/".cache") as run:
        copy=Path(run)/"staged.dwg"
        shutil.copyfile(path,copy)
        assert sha(path)==sha(copy)
        result=subprocess.run([str(acad),"/i",str(copy),"/s",str(ROOT/"tools/inspect_dwg.scr"),"/l","en-US"],
            cwd=run,capture_output=True,timeout=45,creationflags=subprocess.CREATE_NO_WINDOW,
            env={**os.environ,"AXIS_DLL":plugin.resolve().as_posix(),"AXIS_TRACE_LEADERS":"1","AXIS_TRACE_BREP":"1"})
        trace=Path(run)/"axis-native.tsv"
        if trace.exists():
            native_rows=trace.read_text(encoding="utf-8-sig").splitlines()
        else:
            native_rows=[]
    log=result.stdout.decode("utf-16le","replace").replace("\r","")
    assert result.returncode==0 and "AXIS_ERROR" not in log
    observed=re.search(r'AXIS_CHECK dimensions=(\d+) measured_mm=\[([^\]]+)\]',log)
    assert observed,log[-600:]
    values=sorted(float(x) for x in observed[2].split(","))
    assert int(observed[1])==len(values)==ref["dimensions"]
    discrepancy=max(abs(x-y) for x,y in zip(values,sorted(ref["values"])))
    assert discrepancy<.00011
    view=re.search(r'\(AXIS_VIEW \([^)]+\) [\d.]+ (\d+) (\d+)\)',log)
    assert view and int(view[1])==4 and int(view[2])==ref["entities"],log[-350:]
    lines=[(int(j),[float(x),float(y)],[float(u),float(v)]) for j,x,y,u,v in
           re.findall(r"AXIS_EDGE (\d+) ([-.\d]+) ([-.\d]+) ([-.\d]+) ([-.\d]+)",log)]
    assert {line[0] for line in lines}==set(range(ref["leaders"]))
    count=sum(crossings([(a,b),(c,d)]) for (i,a,b),(j,c,d) in itertools.combinations(lines,2) if i!=j)
    linked=re.search(r"AXIS_LINKS linked=(\d+) live=(\d+) errors=(\d+)",log)
    if ref.get("nativeKinds"):
        assert linked and tuple(map(int,linked.groups()))==(len(values),len(values),0),log[-400:]
    return {"nativeRows":native_rows,"linkReport":linked[0] if linked else None,"dimensions":len(values),"lines":len(lines),"crossings":count,"max_error":round(discrepancy,7),
            "dwg_sha256":sha(path),"view":view[0],"measured_mm":values}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--plugin",type=Path,default=ROOT/"bin/Release/Axis.AutoCAD.dll")
    p.add_argument("--acad",type=Path,default=Path(os.environ.get("AutoCADDir",Path(os.environ.get("ProgramW6432","."))/"Autodesk/AutoCAD 2023"))/"accoreconsole.exe")
    p.add_argument("--only",nargs="+")
    args=p.parse_args()
    assert __debug__ and args.plugin.is_file() and args.acad.is_file()
    base=ROOT/"out/public-step-r3"
    cases=sorted(base.glob("cases/*/test.json"))
    totals=[]
    for test in cases:
        ref=json.loads(test.read_bytes())
        code=ref["id"]
        if args.only and code not in args.only:continue
        if code=="FTC08-T" and ref["state"]!="passed":continue
        assert ref["state"]=="passed",code
        entry=inspect(test.parent/"sheet.dwg",ref,args.acad,args.plugin)
        totals.append(entry)
        print(code,entry["dimensions"],"dims",entry["lines"],"lines",entry["crossings"],"crossings",flush=True)
        (test.parent/"reopened.json").write_bytes(json.dumps(entry,indent=2).encode())
    if not args.only:
        assert len(totals)==60
        demo=base/"演示验证/cases/FTC09-B"
        if (demo/"sheet.dwg").exists():
            ref=json.loads((base/"cases/FTC09-B/test.json").read_bytes())
            entry=inspect(demo/"sheet.dwg",ref,args.acad,args.plugin)
            print("Browser export",entry)
            assert not entry["crossings"]
            (demo/"reopened.json").write_bytes(json.dumps(entry,indent=2).encode())
    print(len(totals),"files",{key:sum(r[key] for r in totals) for key in ("dimensions","lines","crossings")})
    assert not any(r["crossings"] for r in totals)

