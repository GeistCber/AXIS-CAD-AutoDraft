"""Independent ten-diameter plate for multi-page integration and regression testing."""
from pathlib import Path
from types import SimpleNamespace
import os,sys,json

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools import public_step as suite


def make_plate(filename):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2,gp_Pnt,gp_Dir
    from OCP.STEPControl import STEPControl_Writer,STEPControl_AsIs
    from OCP.IFSelect import IFSelect_RetDone
    plate=BRepPrimAPI_MakeBox(140,76,8).Shape()
    for n in range(10):
        loc=gp_Pnt(18+26*(n%5),20+36*(n//5),-1)
        tool=BRepPrimAPI_MakeCylinder(gp_Ax2(loc,gp_Dir(0,0,1)),(4+n)/2,10).Shape()
        plate=BRepAlgoAPI_Cut(plate,tool).Shape()
    writer=STEPControl_Writer()
    assert writer.Transfer(plate,STEPControl_AsIs)==IFSelect_RetDone
    assert writer.Write(str(filename))==IFSelect_RetDone


if __name__=="__main__":
    suite.BASE=ROOT/".cache"/"pagination"
    suite.SRC=suite.BASE/"sources"
    suite.SRC.mkdir(exist_ok=True,parents=True)
    target=suite.SRC/"TEN.step"
    if not target.exists():
        make_plate(target)
    row=suite.geometry(("TEN","十组孔位验证板","Generated","local",target.name),"auto")
    assert row["state"]=="exported",row.get("message")
    assert row["pages"]==2 and row["rows"]==10 and row["identified"]==10
    assert sorted(h["dia"] for h in row["groups"])==list(range(4,14))
    if "--host" in sys.argv:
        args=SimpleNamespace(acad=Path(os.environ.get("AutoCADDir",Path(os.environ.get("ProgramW6432","."))/"Autodesk/AutoCAD 2023"))/"accoreconsole.exe",
            template=Path(os.getenv("LOCALAPPDATA"))/"Autodesk/AutoCAD 2023/R24.2/chs/Template/acadiso.dwt",
            plugin=ROOT/"bin"/("Validation" if "--validation" in sys.argv else "Release")/"Axis.AutoCAD.dll")
        suite.host(row,args)
        assert row["state"]=="passed",row.get("message")
        assert not row["host_cross"]
    (suite.BASE/"cases/TEN/test.json").write_bytes(json.dumps(row,ensure_ascii=False,indent=2).encode())
    print(row["state"],row["pages"],"sheets",row["rows"],"holes",row["dimensions"],"native dims")

