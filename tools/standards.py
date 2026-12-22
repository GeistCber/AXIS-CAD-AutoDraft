"""Build independent dimensioned STEP fixtures using constructive solid geometry."""
from pathlib import Path
from math import cos, sin, pi
import json
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeCone
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet, BRepFilletAPI_MakeChamfer
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.STEPControl import STEPControl_Writer, STEPControl_AsIs
from OCP.IFSelect import IFSelect_RetDone
from OCP.TopAbs import TopAbs_EDGE
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Ax2, gp_Pnt, gp_Dir, gp_Vec
from engine.geometry import walk, bounds

ROOT=Path(__file__).resolve().parents[1]
DIR=ROOT/".cache"/"originals"
Z=(0,0,1)
X=(1,0,0)


def box(w,h,d,x=0,y=0,z=0):
    return BRepPrimAPI_MakeBox(gp_Pnt(x,y,z),w,h,d).Shape()


def frame(x,y,z,axis):
    return gp_Ax2(gp_Pnt(x,y,z),gp_Dir(*axis))


def rod(r,h,x=0,y=0,z=0,axis=Z):
    return BRepPrimAPI_MakeCylinder(frame(x,y,z,axis),r,h).Shape()


def merge(a,b):
    op=BRepAlgoAPI_Fuse(a,b)
    op.SimplifyResult()
    return op.Shape()


def cut(a,b):
    op=BRepAlgoAPI_Cut(a,b)
    op.SimplifyResult()
    return op.Shape()


def solids():
    plate=box(110,72,12)
    for x in (15,40,65,90):
        for y in (16,52):
            plate=cut(plate,rod(5,14,x,y,-1))
    yield "plate",plate
    flange=cut(rod(75,16),rod(21,18,z=-1))
    for i in range(6):
        flange=cut(flange,rod(4,18,60*cos(i*pi/3),60*sin(i*pi/3),-1))
    yield "flange",flange
    yield "shaft",merge(merge(rod(20,30,axis=X),rod(15,38,30,axis=X)),rod(12,24,68,axis=X))
    yield "sleeve",cut(rod(20,36),rod(12,38,z=-1))
    plate=box(80,60,20)
    yield "counter",cut(cut(plate,rod(4,22,23,19,-1)),rod(8,7,23,19,14))
    yield "diagonal",cut(cut(plate,rod(4,22,15,15,-1)),rod(4,22,45,55,-1))
    dense=box(148,90,10)
    for x in (12,36,60,84,108,132):
        for y in (15,45,75):
            dense=cut(dense,rod(3,12,x,y,-1))
    yield "dense",dense
    yield "groove",cut(plate,box(52,11,11,12,8,10))
    yield "blind",cut(plate,rod(5,13,24,16,8))
    yield "sink",cut(cut(plate,rod(4,22,27,18,-1)),BRepPrimAPI_MakeCone(frame(27,18,16,Z),4,9,5).Shape())
    slot=merge(merge(box(32,12,9,20,23,12),rod(6,9,20,29,12)),rod(6,9,52,29,12))
    yield "slot",cut(plate,slot)
    yield "key",cut(rod(16,86,axis=X),box(44,8,7,17,-4,12))
    yield "steps",merge(merge(box(90,52,12),box(58,52,9,32,0,12)),box(20,52,11,70,0,21))
    for name,tool,d in (("chamfer",BRepFilletAPI_MakeChamfer,2),("round",BRepFilletAPI_MakeFillet,3)):
        operation=tool(plate)
        seen=set()
        for e in walk(plate,TopAbs_EDGE):
            c,s=bounds(e)
            if s[2]>19 and tuple(c) not in seen:
                seen.add(tuple(c))
                operation.Add(d,TopoDS.Edge_s(e))
        yield name,operation.Shape()
    yield "pocket",cut(plate,box(38,25,12,15,13,9))
    yield "rib",merge(merge(box(86,60,8),box(86,7,40,0,0,8)),box(6,41,21,37,7,8))
    yield "box",cut(box(100,70,48),box(88,58,44,6,6,6))
    poly=BRepBuilderAPI_MakePolygon()
    for x,z in [(0,0),(80,0),(80,10),(40,30),(0,30)]:
        poly.Add(gp_Pnt(x,0,z))
    poly.Close()
    yield "slope",BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(poly.Wire()).Face(),gp_Vec(0,52,0)).Shape()
    yield "cone",BRepPrimAPI_MakeCone(frame(0,0,0,X),25,10,66).Shape()
    yield "side",cut(plate,rod(4,82,-1,26,10,X))
    yield "open",cut(plate,box(32,10,9,-2,15,12))
    yield "boss",merge(merge(plate,box(46,36,8,15,14,20)),rod(11,12,33,28,28))
    yield "ring",cut(plate,cut(rod(22,7,40,30,14),rod(15,9,40,30,13)))
    yield "u",cut(plate,merge(box(36,12,9,-2,23,12),rod(6,9,34,29,12)))
    yield "multibore",cut(cut(cut(plate,rod(3,22,30,30,-1)),rod(6,14,30,30,7)),rod(9,7,30,30,14))


def write():
    DIR.mkdir(exist_ok=True,parents=True)
    for name,shape in solids():
        path=DIR/(name+".step")
        if path.exists():
            continue
        assert BRepCheck_Analyzer(shape).IsValid(),name
        writer=STEPControl_Writer()
        writer.Transfer(shape,STEPControl_AsIs)
        assert writer.Write(str(path))==IFSelect_RetDone,name


if __name__=="__main__":
    write()
