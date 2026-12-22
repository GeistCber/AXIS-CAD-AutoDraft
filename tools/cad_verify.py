"""Run the actual plugin, then reopen each generated DWG in a new Core Console process."""
import json
import argparse
import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from tools import regress,public_step
from tools.reopen_batch import inspect
from tools.regress import ROOT
import re


def check(path,args):
    folder=path.parent
    name=folder.name
    row=json.loads(path.read_bytes())
    if row["state"]!="exported":
        return name,row["state"]
    core=folder/"core.json"
    if not core.exists():
        row=regress.host((name,),args)
    else:
        row=json.loads(core.read_bytes())
    if row["state"]!="passed":
        return name,row["state"]
    n=row["dimensions"]
    assert any(f"AXIS_LINKS linked={n} live={n} errors=0" in l for l in row["log"]),row["log"][:6]
    saved=folder/"reopened.json"
    if not saved.exists():
        report=inspect(folder/"sheet.dwg",row,args.acad,args.plugin)
        saved.write_text(json.dumps(report,indent=2),encoding="utf-8")
    else:
        report=json.loads(saved.read_bytes())
        assert report["dwg_sha256"]==public_step.sha(folder/"sheet.dwg")
    return name,"reopened "+str(n)+" hostCross "+str(row["host_cross"])+" savedCross "+str(report["crossings"])


def run():
    parser=argparse.ArgumentParser()
    parser.add_argument("version")
    parser.add_argument("--only",nargs="+",help="Run only the listed case IDs, requiring every input")
    parser.add_argument("--workers",type=int,default=1)
    parser.add_argument("--plugin",type=Path,default=ROOT/"bin/Release/Axis.AutoCAD.dll")
    parser.add_argument("--acad",type=Path,default=Path(os.environ.get("AutoCADDir","."))/"accoreconsole.exe")
    parser.add_argument("--template",type=Path,default=Path.home()/"AppData/Local/Autodesk/AutoCAD 2023/R24.2/chs/Template/acadiso.dwt")
    args=parser.parse_args()
    assert __debug__ and re.fullmatch("v[0-9][a-z0-9.-]+",args.version)
    public_step.BASE=args.base=ROOT/"out"/("public-step-"+args.version)
    public_step.CACHE.mkdir(exist_ok=True,parents=True)
    assert args.plugin.exists() and args.template.exists() and args.acad.exists()
    paths=sorted(args.base.glob("cases/*/test.json"))
    if args.only:
        paths=[p for p in paths if p.parent.name in args.only]
        assert {p.parent.name for p in paths}==set(args.only)
    assert paths
    def one(path):
        try:
            name,result=check(path,args)
        except Exception as e:
            name,result=path.parent.name,type(e).__name__+" "+str(e)[-180:]
        print(name,result,flush=True)
        return result.startswith("reopened") or result=="no_brep"
    with ThreadPoolExecutor(args.workers) as pool:
        ok=list(pool.map(one,paths))
    print("checked",sum(ok),"/",len(ok))
    if not all(ok):
        raise SystemExit(1)


if __name__=="__main__":
    run()
