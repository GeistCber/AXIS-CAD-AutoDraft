"""Trimmed sphere extrema are on a bounding edge or an included coordinate pole."""
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepClass import BRepClass_FaceClassifier
from OCP.Bnd import Bnd_Box
from OCP.TopAbs import TopAbs_EDGE,TopAbs_IN,TopAbs_ON
from OCP.TopExp import TopExp_Explorer
from OCP.gp import gp_Pnt

def sphere_bounds(face,surface):
    box=Bnd_Box()
    it=TopExp_Explorer(face,TopAbs_EDGE)
    while it.More():
        BRepBndLib.AddOptimal_s(it.Current(),box,False,False)
        it.Next()
    sphere=surface.Sphere()
    for k in range(3):
        for sign in (-1,1):
            xyz=list(sphere.Location().Coord())
            xyz[k]+=sign*sphere.Radius()
            p=gp_Pnt(*xyz)
            if BRepClass_FaceClassifier(face,p,1e-7).State() in (TopAbs_IN,TopAbs_ON):
                box.Add(p)
    if box.IsVoid():
        raise ValueError("修剪球面缺少有效边界")
    return box.Get()[:3],box.Get()[3:]
