"""STEP in millimetres -> analytic features, indexed shaded mesh, projections and a true section."""
import json
import time
import hashlib
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.BRepGProp import BRepGProp
from OCP.BRepLib import BRepLib_ToolTriangulatedShape
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.Bnd import Bnd_Box
from OCP.GCPnts import GCPnts_QuasiUniformDeflection
from OCP.GProp import GProp_GProps
from OCP.HLRAlgo import HLRAlgo_Projector
from OCP.HLRBRep import HLRBRep_PolyAlgo, HLRBRep_PolyHLRToShape, HLRBRep_Algo, HLRBRep_HLRToShape
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_FACE,TopAbs_SOLID,TopAbs_EDGE,TopAbs_REVERSED
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Ax2,gp_Dir,gp_Pln,gp_Pnt,gp_Trsf

from .features import identify
from .recognition import extract
from .views import score,extra_planes

from .topology import FRAMES


def walk(shape,kind):
    if shape.IsNull():
        return
    it=TopExp_Explorer(shape,kind)
    while it.More():
        yield it.Current()
        it.Next()


def bounds(s):
    b=Bnd_Box()
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Sphere
    from .extrema import sphere_bounds
    for face in walk(s,TopAbs_FACE):
        face=TopoDS.Face_s(face)
        sf=BRepAdaptor_Surface(face)
        if sf.GetType()==GeomAbs_Sphere:
            for xyz in sphere_bounds(face,sf):
                b.Add(gp_Pnt(*xyz))
        else:
            BRepBndLib.AddOptimal_s(face,b,False,False)
    if b.IsVoid():
        raise ValueError("没有可量测的实体边界。请从原 CAD 导出含精确曲面的 STEP 实体，纯三角网格无法标注。")
    lo,hi=np.array(b.Get()).reshape(2,3)
    return (hi+lo)/2,hi-lo


def read(path,axis,choices=None):
    reader=STEPControl_Reader()
    if reader.ReadFile(str(path))!=IFSelect_RetDone or not reader.TransferRoots():
        raise ValueError("STEP 无法读取，请检查文件是否完整")
    solids=list(walk(reader.OneShape(),TopAbs_SOLID))
    if len(solids)!=1:
        raise ValueError(f"需要 1 个实体，当前文件有 {len(solids)} 个。请先导出单个零件。")
    solid=solids[0]
    center,size=bounds(solid)
    if min(size)<.001 or max(size)>1e6 or not np.isfinite(size).all():
        raise ValueError("实体尺寸超出工作范围")
    def oriented(key):
        mat=np.array(FRAMES[key],dtype=float)
        tr=gp_Trsf()
        tr.SetValues(*np.column_stack((mat,-mat@center)).ravel())
        return BRepBuilderAPI_Transform(solid,tr,False).Shape(),key,np.abs(mat)@size,center

    # Reuse one STEP translation. Rigid rotations only change the location of
    # the shape. Expensive projection and meshing run for the chosen view only.
    if axis!="auto" and choices is None:
        return oriented(axis)
    candidates=[]
    for key in ("X","-Y","Z"):
        local,_,dims,_=oriented(key)
        groups,_,_=identify(TopoDS.Face_s(f) for f in walk(local,TopAbs_FACE))
        points={tuple(p) for g in groups for p in g["pts"]}
        candidates.append(dict(axis=key,positions=len(points),segments=sum(g["count"] for g in groups),
                               groups=len(groups),thickness=round(float(dims[2]),6)))
    # One counterbore can have several depths at a single XY position.
    best=score(candidates,(TopoDS.Face_s(f) for f in walk(solid,TopAbs_FACE)),size)
    if choices is not None:
        choices.extend(candidates)
    return oriented(best["axis"] if axis=="auto" else axis)


def triangulate(faces,groups,path):
    face_id={f:h["id"] for h in groups for f in h["faces"]}
    # Keep the existing binary layout but avoid millions of boxed Python
    # floats, indices and tuples alongside the OCCT shape and final buffers.
    meshes=[]
    vertices=triangles=0
    for face in faces:
        loc=TopLoc_Location()
        tri=BRep_Tool.Triangulation_s(face,loc)
        meshes.append((tri,loc))
        if tri and tri.NbTriangles():
            vertices+=tri.NbNodes()
            triangles+=tri.NbTriangles()
    if not triangles:
        raise ValueError("实体没有可显示的三角面")
    pos=np.empty((vertices,7),dtype="<f4")
    idx=np.empty((triangles,3),dtype="<u4")
    vi=ti=0
    ranges=[]
    for fid,face in enumerate(faces):
        ranges.append(vi)
        tri,loc=meshes[fid]
        if not tri or tri.NbTriangles()==0:
            continue
        BRepLib_ToolTriangulatedShape.ComputeNormals_s(face,tri)
        tr=loc.Transformation()
        reverse=face.Orientation()==TopAbs_REVERSED
        base=vi-1
        for i in range(1,tri.NbNodes()+1):
            p=tri.Node(i).Transformed(tr)
            n=tri.Normal(i).Transformed(tr)
            if reverse:
                n.Reverse()
            pos[vi]=(*p.Coord(),*n.Coord(),face_id.get(fid,0))
            vi+=1
        for i in range(1,tri.NbTriangles()+1):
            a,b,c=tri.Triangle(i).Get()
            idx[ti]=(a+base,c+base,b+base) if reverse else (a+base,b+base,c+base)
            ti+=1
    assert vi==vertices and ti==triangles
    with path.open("wb") as f:
        np.asarray([len(pos),len(idx)],dtype="<u4").tofile(f)
        pos.tofile(f)
        idx.tofile(f)
    return len(idx),ranges+[len(pos)]


def paths(segments):
    # Join discretized edges into polylines to retain dash phase and keep DXF small.
    links=defaultdict(set)
    for a,b in segments:
        if a!=b:
            links[a].add(b)
            links[b].add(a)
    chains=[]
    keys=sorted(links,key=lambda a:len(links[a])==2)
    for start in keys:
        while links[start]:
            line=[start]
            curr=start
            while links[curr]:
                end=links[curr].pop()
                links[end].remove(curr)
                line.append(end)
                curr=end
                if len(links[curr])!=1 or curr==start:
                    break
            chains.append(line)
    return chains


def exact(s,normal,span):
    algo=HLRBRep_Algo()
    algo.Add(s)
    algo.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(),gp_Dir(*normal),gp_Dir(*((0,1,0) if abs(normal[0])==1 else (1,0,0))))))
    algo.Update()
    algo.Hide()
    out=HLRBRep_HLRToShape(algo)
    def lines(shapes):
        result=[]
        for compound in shapes:
            for edge in walk(compound,TopAbs_EDGE):
                c=BRepAdaptor_Curve(TopoDS.Edge_s(edge))
                gen=GCPnts_QuasiUniformDeflection(c,max(.0002,span*.00006))
                if gen.IsDone():
                    p=(gen.Value(i) for i in range(1,gen.NbPoints()+1))
                    result.append([(round(q.X(),5),round(q.Y(),5)) for q in p])
        return result
    return dict(v=lines([out.VCompound(),out.OutLineVCompound(),out.Rg1LineVCompound()]),
                h=lines([out.HCompound(),out.OutLineHCompound()]))


def project(s,normal):
    algo=HLRBRep_PolyAlgo()
    algo.Load(s)
    algo.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(),gp_Dir(*normal),gp_Dir(*((0,1,0) if abs(normal[0])==1 else (1,0,0))))))
    algo.Update()
    out=HLRBRep_PolyHLRToShape()
    out.Update(algo)

    def lines(shapes):
        for compound in shapes:
            for edge in walk(compound,TopAbs_EDGE):
                c=BRepAdaptor_Curve(TopoDS.Edge_s(edge))
                a,b=(c.Value(t) for t in (c.FirstParameter(),c.LastParameter()))
                yield (round(a.X(),4),round(a.Y(),4)),(round(b.X(),4),round(b.Y(),4))
    visible=set(tuple(sorted(seg)) for seg in lines([out.VCompound(),out.OutLineVCompound()]))
    hidden=set(tuple(sorted(seg)) for seg in lines([out.HCompound(),out.OutLineHCompound()]))
    return dict(v=paths(visible),h=paths(hidden-visible))


def section(s,y,span,k=1):
    cut=BRepAlgoAPI_Section(s,gp_Pln(gp_Pnt(0,y,0),gp_Dir(0,1,0)) if k==1 else gp_Pln(gp_Pnt(y,0,0),gp_Dir(1,0,0)))
    if not cut.IsDone():
        return []
    curves=[]
    for e in walk(cut.Shape(),TopAbs_EDGE):
        c=BRepAdaptor_Curve(TopoDS.Edge_s(e))
        gen=GCPnts_QuasiUniformDeflection(c,max(.0005,span*.00005))
        if not gen.IsDone():
            return []
        points=[gen.Value(i) for i in range(1,gen.NbPoints()+1)]
        curves.append([(round(p.X() if k==1 else p.Y(),5),round(p.Z(),5)) for p in points])
    return curves


def process(path,folder,axis="auto",progress=print):
    folder=Path(folder)
    folder.mkdir(exist_ok=True,parents=True)
    progress("读取 STEP 实体")
    choices=[]
    shape,axis,size,origin=read(path,axis,choices)
    faces=[TopoDS.Face_s(f) for f in walk(shape,TopAbs_FACE)]
    progress("合并同轴面 · 核对分度")
    groups,off,partial=identify(faces)
    topology,features=extract(faces,size.tolist(),groups)
    from .local_form import local_form
    local_form(shape,topology,features,faces)
    w,h,d=size
    central=[g for g in groups if g["count"]==1 and math.hypot(*g["pts"][0])<min(w,h)*.15]
    datum=max(central,key=lambda g:g["dia"])["pts"][0] if central else [0.,0.]
    props=GProp_GProps()
    BRepGProp.VolumeProperties_s(shape,props)
    progress("建立三维网格")
    BRepMesh_IncrementalMesh(shape,max(.002,max(size)*.00018),False,.11,True)
    ntri,ranges=triangulate(faces,groups,folder/"part.bin")
    progress("投影主视图 · 计算遮挡")
    use_exact=len(faces)<=1900
    fallback=[]
    timings={}
    def view(direction):
        if not use_exact:
            return project(shape,direction)
        t=time.monotonic()
        # The parent supervises each blocking OCCT call outside of its GIL.
        marker=folder/"active-view"
        marker.write_text(str(direction),encoding="ascii")
        try:
            lines=exact(shape,direction,max(size))
        finally:
            timings[str(direction)]=round(time.monotonic()-t,4)
            marker.unlink(missing_ok=True)
        k=next(i for i,v in enumerate(direction) if v)
        w,h=[v for i,v in enumerate(size) if i!=k]
        if any(abs(x)>w/2+.005 or abs(y)>h/2+.005 for group in lines.values() for line in group for x,y in line):
            # Never anchor a dimension to a spurious unbounded HLR curve.
            fallback.append("XYZ"[k])
            return project(shape,direction)
        return lines
    top=view((0,0,1))
    progress("投影侧视图 · 生成剖面")
    front=view((0,-1,0))
    sec=section(shape,datum[1],max(size))
    cuts=extra_planes(features,datum[1],size)
    for cut in cuts:
        cut["lines"]=section(shape,cut["offset"],max(size),cut["axis"])
    extra={"iso":project(shape,(1,-1,1))}
    extra["iso"]["h"]=[]
    # Only compute opposite hidden-line sets when requested by different facing features.
    dirs={"left":(-1,0,0),"rear":(0,1,0),"bottom":(0,0,-1)}
    for key,normal in dirs.items():
        if any(f["type"]=="plane" and tuple(f["normal"])==normal and
               abs(f["center"][f["axis"]])<size[f["axis"]]/2-.001 for f in topology["faces"] if f["axis"] is not None):
            extra[key]=project(shape,normal)
    slope=next((topology["faces"][f["faces"][0]] for f in features if f["type"]=="斜面"),None)
    if slope is not None:
        extra["aux"]=project(shape,tuple(slope["normal"]))
    data=dict(size=size.round(6).tolist(),axis=axis,choices=choices,origin=origin.round(6).tolist(),faces=len(faces),
              volume=round(abs(props.Mass()),3),triangles=ntri,groups=groups,datum=datum,off=off,
              partType=choices[0]["family"],fallback=fallback,cuts=cuts,extraViews=extra,
              topology=topology,features=features,ranges=ranges,side=view((1,0,0)),partial=partial,top=top,front=front,section=sec,exact=use_exact)
    data.update(sourceHash=hashlib.sha256(Path(path).read_bytes()).hexdigest(),viewSeconds=timings,
                missingMesh=[i for i,(x,y) in enumerate(zip(ranges,ranges[1:])) if x==y])
    from .typical import families
    families(data)
    (folder/"part.json").write_text(json.dumps(data,separators=(",",":")),encoding="utf-8")
    return data


if __name__=="__main__":
    import sys
    import time
    start=time.perf_counter()
    result=process(*sys.argv[1:],progress=lambda m:print(m,flush=True))
    print("done",result["faces"],result["triangles"],result["axis"],round(time.perf_counter()-start,2))
