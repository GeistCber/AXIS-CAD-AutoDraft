"""Rebuild the sample drawings, measure the DXF entities, optionally import into AutoCAD Core."""
import argparse
import csv
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from time import sleep
from xml.etree.ElementTree import parse

import ezdxf

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.server import SAMPLES,prepare,workers,jobs,sheet_for,save
from engine.features import pattern,closed
from engine.export import export

parser=argparse.ArgumentParser()
parser.add_argument("--host",action="store_true",help="Run local AutoCAD 2023 Core Console on disposable drawings")
parser.add_argument("--publish",action="store_true",help="Save new bundles in out and update the AXISIN import target")
parser.add_argument("--acad",type=Path,default=Path(os.environ.get("AutoCADDir",Path(os.environ.get("ProgramW6432","."))/"Autodesk/AutoCAD 2023"))/"accoreconsole.exe")
parser.add_argument("--template",type=Path,default=Path.home()/"AppData/Local/Autodesk/AutoCAD 2023/R24.2/chs/Template/acadiso.dwt")
args=parser.parse_args()
expected={"ax":(97,"Z",12,5),"small":(357,"Z",7,4),"large":(1551,"Z",13,6)}


def host(folder,values):
    # Never pass an existing template or user drawing as /i. All edits go to a scratch copy.
    assert args.acad.is_file() and args.template.is_file()
    script=ROOT/"tools/host.scr"
    plugin=ROOT/"bin/Release/Axis.AutoCAD.dll"
    assert plugin.is_file()
    work=Path(tempfile.mkdtemp(dir=ROOT/".cache"))
    if not args.publish:
        # Match the plug-in's relative paths without changing the live workspace pointer.
        private=work/"bin"/"Release"/plugin.name
        private.parent.mkdir(parents=True)
        shutil.copyfile(plugin,private)
        plugin=private
        dest=work/"out"/"test"
        dest.mkdir(parents=True)
        shutil.copyfile(folder/"sheet.dxf",dest/"sheet.dxf")
        shutil.copyfile(folder/"sheet.dxf",dest.parent/"latest.dxf")
        folder=dest
    blank=work/"blank.dwg"
    shutil.copyfile(args.template,blank)
    assert blank.resolve().parent==work.resolve() and not blank.samefile(args.template)
    proc=subprocess.run([str(args.acad),"/i",str(blank),"/s",str(script),"/l","en-US"],
                        cwd=work,capture_output=True,timeout=55,creationflags=subprocess.CREATE_NO_WINDOW,
                        env={**os.environ,"AXIS_DLL":plugin.as_posix()})
    log=proc.stdout.decode("utf-16le","replace").replace("\r","")
    for line in log.splitlines():
        if "AXIS_" in line:
            print(line)
    assert not proc.returncode and "AXIS_ERROR" not in log,log[-1000:]
    assert f"AXIS_DWG_REOPENED dimensions={len(values)} mm" in log
    assert "AXIS_IMPORTED entities=" in log
    assert f"AXIS_GRAPHICS ready={len(values)}/{len(values)}" in log
    assert f"AXIS_REVIEW dimensions={len(values)} skipped=0 symbols_invalid=0" in log
    assert log.index("AXIS_GRAPHICS")<log.index("AXIS_REVIEW")<log.index("AXIS_CHECK")<log.index("AXIS_DWG_REOPENED")
    got=[float(s) for s in re.search(r"measured_mm=\[([^\]]+)\]",log)[1].split(",")]
    assert len(got)==len(values) and all(abs(a-b)<.00011 for a,b in zip(sorted(values),sorted(got)))
    with (folder/"sheet.dwg").open("rb") as f:
        assert f.read(6)==b"AC1032"


def check_sample(sample,key):
    assert jobs[key].get("ready"),jobs[key]
    q=dict(key=key,**sample)
    sheet=sheet_for(q)
    name=sample["id"]
    data=sheet.data
    assert (data["faces"],data["axis"],len(sheet.dims),len(sheet.groups))==expected[name]
    assert data["section"] and data["top"]["v"] and data["front"]["v"]
    assert data["volume"]>0 and data["triangles"]>100
    if name=="large":
        first,second=sheet.groups[:2]
        assert (first["count"],first["dia"],first["pattern"]["diameter"],first["pattern"]["pitch"])==(8,10,150,45)
        p=second["pattern"]
        assert (second["count"],second["dia"],p["diameter"],p["equal"],p["minAngle"],p["maxAngle"])==(10,8.5,280,False,24,39)
    if name=="ax":
        assert data["size"]==[160,160,52]
        assert sorted(h["dia"] for h in sheet.groups)==[3.3,11,18,42,56]
    if name=="small":
        assert [(v["axis"],v["positions"]) for v in data["choices"]]==[("X",3),("-Y",3),("Z",4)]
        assert [(g["dia"],g["count"]) for g in sheet.groups]==[(2.5,2),(9,1),(2.5,1),(8,1)]
        manual=prepare("small","-Y")
        while not (jobs[manual].get("ready") or jobs[manual].get("error")):
            sleep(.2)
        other=sheet_for({**q,"key":manual})
        assert other.data["axis"]=="-Y" and len(other.dims)==8
        assert other.groups[0]["count"]==2 and other.groups[0]["dia"]==4.2
    assert not sheet_for({**q,"marked":False}).dims
    assert len(sheet_for({**q,"ids":[1]}).groups)==1
    if args.publish:
        folder=Path(save(sheet)["folder"])
    else:
        folder=ROOT/".cache"/"checks"/name
        export(sheet,folder)
    doc=ezdxf.readfile(folder/"sheet.dxf")
    audit=doc.audit()
    assert not audit.errors and not audit.fixes and doc.units==4
    assert doc.header["$EXTMIN"][0]<doc.header["$EXTMAX"][0]<1e6
    dims=list(doc.modelspace().query("DIMENSION"))
    values=[e.get_measurement() for e in dims]
    assert len(values)==len(sheet.dims)
    for entity,dm in zip(dims,sheet.dims):
        assert abs(entity.get_measurement()-dm["value"])<.0001
        assert "<>" in entity.dxf.text and entity.get_geometry_block() is not None
        assert "%%c" not in entity.dxf.text.lower()
    with (folder/"holes.csv").open(encoding="utf-8-sig") as f:
        rows=list(csv.reader(f))
    assert len(rows)==1+sum(h["count"] for h in sheet.groups)
    assert parse(folder/"sheet.svg").getroot().get("viewBox")=="0 0 420 297"
    assert (folder/"sheet.pdf").read_bytes().startswith(b"%PDF")
    print(name,len(doc.modelspace()),"entities,",len(dims),"native dimensions,",len(rows)-1,"cylinder rows",folder)
    if args.host:
        host(folder,values)


if __name__=="__main__":
    assert pattern([[0,0],[1,0],[2,0]]) is None
    assert pattern([[1,0],[0,1],[-1,0],[0,-1]])["equal"]
    assert pattern([[1,0],[0,1],[-1,0],[0,-1.1]]) is None
    assert closed([(0,math.pi),(math.pi,math.pi)]) and not closed([(0,math.pi)]*2)
    pairs=[(s,prepare(s["id"],"auto")) for s in sorted(SAMPLES,key=lambda x:x["id"]=="large")]
    for _,key in pairs:
        while not (jobs[key].get("ready") or jobs[key].get("error")):
            sleep(.2)
    for sample,key in pairs:
        check_sample(sample,key)
    workers.shutdown()
    print("Verified",len(pairs),"sample(s).")
