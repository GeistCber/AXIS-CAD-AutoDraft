"""Construct the original AX-160 hub as B-rep and round-trip it through STEP."""
from math import pi, sin, cos
from pathlib import Path

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeRevol
from OCP.gp import gp_Ax1, gp_Ax2, gp_Pnt, gp_Dir
from OCP.STEPControl import STEPControl_Writer, STEPControl_AsIs
from OCP.IFSelect import IFSelect_RetDone
from OCP.BRepCheck import BRepCheck_Analyzer


def build():
    profile = [(22,0),(69,0),(70,1),(70,4),(79,4),(80,5),(80,20),(79,21),
               (53,21),(53,23),(51,25),(46,25),(40,39),(40,45),(39,46),
               (35,46),(35,51),(34,52),(29,52),(28,51),(28,39),(21,39),(21,1)]
    poly = BRepBuilderAPI_MakePolygon()
    for r,z in profile:
        poly.Add(gp_Pnt(r,0,z))
    poly.Close()
    solid = BRepPrimAPI_MakeRevol(BRepBuilderAPI_MakeFace(poly.Wire()).Face(),
                                     gp_Ax1(gp_Pnt(),gp_Dir(0,0,1)),2*pi).Shape()
    for i in range(8):
        for offset, distance, r, start in [(0,64,5.5,-1),(0,64,9,13),
                                           (.5,85,11,2),(.5,31.5,1.65,42)]:
            ang = (i+offset)*pi/4
            pos = gp_Pnt(distance*cos(ang),distance*sin(ang),start)
            tool = BRepPrimAPI_MakeCylinder(gp_Ax2(pos,gp_Dir(0,0,1)),r,60).Shape()
            solid = BRepAlgoAPI_Cut(solid,tool).Shape()
    if not BRepCheck_Analyzer(solid).IsValid():
        raise RuntimeError("Invalid AX-160")
    return solid


if __name__ == "__main__":
    target = Path(__file__).resolve().parents[1]/"samples"/"AX-160.step"
    target.parent.mkdir(exist_ok=True)
    writer = STEPControl_Writer()
    writer.Transfer(build(),STEPControl_AsIs)
    assert writer.Write(str(target)) == IFSelect_RetDone
