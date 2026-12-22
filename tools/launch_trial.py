"""Launch an explicitly requested AutoCAD 2023 desktop trial with a private plug-in root."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

ROOT=Path(__file__).resolve().parents[1]


def launch():
    p=argparse.ArgumentParser()
    p.add_argument("name")
    p.add_argument("--only",nargs="+")
    p.add_argument("--previous",type=Path,help="Folder containing the two preserved comparison DWGs")
    p.add_argument("--recording",type=Path,help="Use this exact web export for the last case and try an edit in a scratch copy")
    p.add_argument("--pick",action="append",default=[],help="case:dimension for the desktop close-up")
    p.add_argument("--evidence-only",action="store_true",help="Do not retain extra DWG tabs after checking the saved copies")
    p.add_argument("--source",default="desktop-product")
    p.add_argument("--comparison",action="store_true",help="Use staged layout comparisons and frame both sheets")
    p.add_argument("--template",type=Path,default=Path.home()/"AppData/Local/Autodesk/AutoCAD 2023/R24.2/chs/Template/acadiso.dwt")
    p.add_argument("--bin",type=Path,default=ROOT/"bin/Probe")
    args=p.parse_args()
    assert __debug__ and all(re.fullmatch("[a-zA-Z0-9-]+",v) for v in [args.name,args.source])
    home=ROOT/"out"/args.name
    assert not home.exists()
    source=ROOT/"out"/args.source/"cases"
    inputs=args.only or ["REF-slot","REF-box","REF-boss","REF-dense","BOX905","BOX907","FTC10-B","FTC10-B-Z","AX-160","gt","gt-small","REF-shaft"]
    meta="layout.json" if args.comparison else "web.json"
    assert all(re.fullmatch("[a-zA-Z0-9-]+",v) and (source/v/meta).is_file() for v in inputs)
    runtime=home/"bin/Release"
    runtime.mkdir(exist_ok=False,parents=True)
    for f in ("Axis.AutoCAD.dll","Axis.Probe.dll"):
        shutil.copyfile((ROOT/"bin/Release" if f=="Axis.AutoCAD.dll" else args.bin)/f,runtime/f)
    shutil.copyfile(args.template,home/"blank.dwt")
    initial=home/("AXIS-"+args.name+".dwg" if args.comparison else "AXIS-live.dwg")
    if args.recording:
        # A blank millimetre database avoids dependencies on local template
        # shape fonts while the probe runs on the configured ISO template.
        import ezdxf
        initial=home/("AXIS-"+args.name+".dxf")
        ezdxf.new("R2018",units=4).saveas(initial)
    else:
        shutil.copyfile(args.template,initial)
    log=[]
    for code in inputs:
        folder=source/code
        info=json.loads((folder/meta).read_bytes())
        evidence=folder/"engineering.json"
        if args.recording and code==inputs[-1]:
            folder=args.recording
            rec=json.loads((folder/"export.json").read_bytes())
            assert rec["decision"]["model"]==info["sha256"] and rec["dims"]==info["dimensions"]
            info["dxf"]=rec["decision"]["sha256"]
        assert hashlib.sha256((folder/"sheet.dxf").read_bytes()).hexdigest()==info["dxf"]
        bundle=home/"out"/code
        bundle.mkdir(exist_ok=False,parents=True)
        shutil.copyfile(folder/"sheet.dxf",bundle/"sheet.dxf")
        approval=folder/"sheet.ok"
        if not approval.exists():raise ValueError("缺少导出准入记录 "+code)
        for sub in (bundle,bundle.parent):
            (sub/"approved").mkdir(exist_ok=True)
            shutil.copyfile(approval,sub/"approved"/(info["dxf"]+".ok"))
        if args.previous and code in ("gt","gt-small"):
            shutil.copyfile(args.previous/code/("AXIS-"+code+".dwg"),bundle/("P0-"+code+".dwg"))
        if not args.comparison and evidence.exists():
            native=json.loads(evidence.read_bytes())["native"]
            links={d["id"]:d["fid"] for d in native}
            assert len(links)==info["dimensions"]
            (bundle/"links.tsv").write_text("".join(f"{k}\t{v}\n" for k,v in links.items()),encoding="ascii")
            key=dict(p.split(":",1) for p in args.pick).get(code)
            if key:
                assert key in links
                (bundle/"target.txt").write_text(key,encoding="ascii")
            if args.recording and code==inputs[-1]:
                (bundle/"experiment").touch()
                (bundle/"keep").touch()
        if args.comparison:
            if info.get("target"):
                assert info["target"] in info["links"]
                (bundle/"target.txt").write_text(info["target"],encoding="ascii")
            (bundle/"layout.txt").write_text("\t".join(str(int(info[k])) for k in ("focus","pages","register")),encoding="ascii")
            if "links" in info:
                assert len(info["links"])==info["dimensions"]
                (bundle/"links.tsv").write_text("".join(f"{k}\t{v}\n" for k,v in info["links"].items()),encoding="ascii")
        if not args.evidence_only and info.get("keep",True) and (args.comparison or code in ("REF-shaft","gt","gt-small","AX-160","BOX905")):
            (bundle/"keep").touch()
        log.append(code+"\t"+str(info["dimensions"]))
    (home/"cases.tsv").write_text("\n".join(log),encoding="ascii")
    shutil.copyfile(source/inputs[0]/"sheet.dxf",home/"out/latest.dxf")
    env=dict(os.environ,AXIS_PROBE=str(home),AXIS_DLL=(runtime/"Axis.AutoCAD.dll").as_posix(),
             AXIS_TRIAL_DLL=(runtime/"Axis.Probe.dll").as_posix())
    startup=None
    if args.comparison or args.recording:
        startup=subprocess.STARTUPINFO()
        startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow=3  # SW_SHOWMAXIMIZED for a two-frame desktop review
    proc=subprocess.Popen([str(Path(os.environ["AutoCADDir"])/"acad.exe"),str(initial),
                           "/nologo","/b",str(ROOT/"tools/live.scr")],cwd=home,env=env,
                           stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,startupinfo=startup)
    print("AutoCAD",proc.pid,home,flush=True)
    for _ in range(35):
        if (home/"live.tsv").exists():
            break
        if proc.poll() is not None:
            raise SystemExit("Desktop exited during startup: "+str(proc.returncode))
        time.sleep(1)


if __name__=="__main__":
    launch()
