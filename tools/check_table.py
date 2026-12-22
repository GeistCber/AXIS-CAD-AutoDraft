"""Verify real native table conversion on a fresh isolated document."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
import sys
import re
import json

ROOT=Path(__file__).resolve().parents[1]


def run(plugin,case):
    source=json.loads((case/"engineering.json").read_bytes())
    expected=len(source["coordinates"])
    assert expected and not (case/"native_table.json").exists()
    with tempfile.TemporaryDirectory(dir=ROOT/".cache") as work:
        root=Path(work)
        drawing=root/"test.dwg"
        dll=root/"bin/Release/Axis.AutoCAD.dll"
        dll.parent.mkdir(parents=True)
        (root/"out").mkdir()
        shutil.copyfile(plugin,dll)
        shutil.copyfile(case/"sheet.dxf",root/"out/latest.dxf")
        shutil.copyfile(Path.home()/"AppData/Local/Autodesk/AutoCAD 2023/R24.2/chs/Template/acadiso.dwt",drawing)
        p=subprocess.run([str(Path(os.environ["AutoCADDir"])/"accoreconsole.exe"),"/i",str(drawing),
            "/s",str(ROOT/"tools/check_table.scr"),"/l","en-US"],cwd=work,capture_output=True,
            env={**os.environ,"AXIS_DLL":dll.as_posix()},timeout=80,creationflags=subprocess.CREATE_NO_WINDOW)
        log=p.stdout.decode("utf-16le","replace").replace("\r","")
        count=len({r["page"] for r in source["coordinates"]})
        print(log[-950:])
        assert p.returncode==0 and f"AXIS_TABLE tables={count} rows={expected}" in log
        assert re.search(r'\("AXIS_NATIVE_TABLE" '+str(count)+r'\)',log)
        assert "errors=0" in log
        (case/"native_table.json").write_text(json.dumps(dict(tables=count,rows=expected)),encoding="utf-8")


if __name__=="__main__":
    run(Path(sys.argv[1]),Path(sys.argv[2]))
