"""Analytic face graph in the centred, oriented, millimetre frame. Face indices match the mesh."""
import math
from collections import defaultdict
from itertools import combinations


from .features import closed

AXES = ((1,2),(0,2),(0,1))
# View basis vectors, X cross Y gives the outward viewing direction.
FRAMES={
    "Z":((1,0,0),(0,1,0),(0,0,1)),
    "-Z":((1,0,0),(0,-1,0),(0,0,-1)),
    "-Y":((1,0,0),(0,0,1),(0,-1,0)),
    "Y":((-1,0,0),(0,0,1),(0,1,0)),
    "X":((0,1,0),(0,0,1),(1,0,0)),
    "-X":((0,-1,0),(0,0,1),(-1,0,0))
}
TOL = .001


def rnd(v):
    return round(float(v), 5)


def vec(p):
    return [rnd(v) for v in p]


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def cardinal(d):
    return next((i for i,v in enumerate(d) if abs(v)>1-1e-9),None)


def indices(shape,kind,table):
    from OCP.TopExp import TopExp_Explorer
    it=TopExp_Explorer(shape,kind)
    found=set()
    while it.More():
        found.add(table.Add(it.Current())-1)
        it.Next()
    return sorted(found)


def graph(faces):
    # Only load OCCT in the STEP worker, not in the persistent preview server.
    from OCP.BRepAdaptor import BRepAdaptor_Surface,BRepAdaptor_Curve
    from OCP.BRep import BRep_Tool
    from OCP.TopoDS import TopoDS
    from OCP.GeomAbs import GeomAbs_Line, GeomAbs_Circle
    from OCP.BRepBndLib import BRepBndLib
    from OCP.BRepGProp import BRepGProp
    from OCP.Bnd import Bnd_Box
    from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane, GeomAbs_Cone, GeomAbs_Sphere
    from OCP.GProp import GProp_GProps
    from OCP.TopAbs import TopAbs_REVERSED, TopAbs_EDGE, TopAbs_VERTEX
    from OCP.TopTools import TopTools_IndexedMapOfShape
    records=[]
    edges,vertices=TopTools_IndexedMapOfShape(),TopTools_IndexedMapOfShape()
    owners=defaultdict(list)
    for i,face in enumerate(faces):
        for e in indices(face,TopAbs_EDGE,edges):
            owners[e].append(i)
        sf=BRepAdaptor_Surface(face)
        rev=face.Orientation()==TopAbs_REVERSED
        b=Bnd_Box()
        BRepBndLib.AddOptimal_s(face,b,False,False)
        p=GProp_GProps()
        BRepGProp.SurfaceProperties_s(face,p)
        rec=dict(id=i,lo=vec(b.Get()[:3]),hi=vec(b.Get()[3:]),area=rnd(p.Mass()),
                 center=vec(p.CentreOfMass().Coord()),adj=[],axis=None,type="free")
        if sf.GetType()==GeomAbs_Sphere:
            from .extrema import sphere_bounds
            low,high=sphere_bounds(face,sf)
            rec.update(type="sphere",origin=vec(sf.Sphere().Location().Coord()),radius=rnd(sf.Sphere().Radius()),
                       inward=rev,lo=vec(low),hi=vec(high))
        if sf.GetType()==GeomAbs_Plane:
            n=sf.Plane().Axis().Direction().Coord()
            oriented=[-v if rev else v for v in n]
            rec.update(type="plane",axis=cardinal(n),normal=vec(oriented))
            if rec["axis"] is None and sum(abs(v)<1e-5 for v in oriented)==1:
                rec.update(exactNormal=oriented,straightDirections=[])
        elif sf.GetType() in (GeomAbs_Cylinder,GeomAbs_Cone):
            cyl=sf.GetType()==GeomAbs_Cylinder
            obj=sf.Cylinder() if cyl else sf.Cone()
            d=obj.Axis().Direction().Coord()
            k=cardinal(d)
            loc=obj.Location().Coord()
            u,v=sf.FirstUParameter(),sf.LastUParameter()
            rec.update(type="cylinder" if cyl else "cone",axis=k,inward=rev,
                       origin=vec(loc),normal=vec(d),sweep=v-u)
            if k is not None:
                a,c=AXES[k]
                t=sf.Value((u+v)/2,(sf.FirstVParameter()+sf.LastVParameter())/2).Coord()
                phase=math.atan2(t[c]-loc[c],t[a]-loc[a])
                rec.update(angle=phase-(v-u)/2,midAngle=phase)
            if cyl and k is None:
                rec["axialEnds"]=[]
            if cyl:
                rec.update(radius=rnd(obj.Radius()),rims=[])
            elif k is not None:
                r=[abs(obj.RefRadius()+(z-loc[k])/d[k]*math.tan(obj.SemiAngle()))
                   for z in (rec["lo"][k],rec["hi"][k])]
                rec.update(radii=vec(r),half=rnd(math.degrees(abs(obj.SemiAngle()))),rims=[])
        records.append(rec)
    links=[]
    for e,pair in owners.items():
        # A shared circular edge is actual evidence of an opening, shoulder or
        # cap. Face extrema alone also include trimmed/intersecting cylinders.
        slopes=[records[i] for i in pair if "straightDirections" in records[i]]
        walls=[records[i] for i in pair if "rims" in records[i] and records[i]["axis"] is not None]
        for i in pair:
            if "axialEnds" in records[i] and len(pair)==2:
                curve=BRepAdaptor_Curve(TopoDS.Edge_s(edges.FindKey(e+1)))
                if curve.GetType()==GeomAbs_Circle:
                    obj=curve.Circle()
                    if abs(obj.Radius()-records[i]["radius"])<TOL and abs(dot(obj.Axis().Direction().Coord(),records[i]["normal"]))>.99999:
                        records[i]["axialEnds"].append(dict(edge=e,neighbor=next(j for j in pair if j!=i),
                            center=vec(obj.Location().Coord()),span=curve.LastParameter()-curve.FirstParameter()))
        if slopes or (walls and len(pair)==2):
            curve=BRepAdaptor_Curve(TopoDS.Edge_s(edges.FindKey(e+1)))
            if slopes and curve.GetType()==GeomAbs_Line:
                for s in slopes:
                    s["straightDirections"].append(dict(edge=e,unit=list(curve.Line().Direction().Coord())))
            if walls and len(pair)==2 and curve.GetType()==GeomAbs_Circle:
                circle=curve.Circle()
                k=cardinal(circle.Axis().Direction().Coord())
                c=circle.Location().Coord()
                t,u=curve.FirstParameter(),curve.LastParameter()
                p=curve.Value((t+u)/2).Coord()
                for wall in walls:
                    if k!=wall["axis"]:
                        continue
                    if wall["type"]=="cylinder":
                        if abs(circle.Radius()-wall["radius"])>TOL:
                            continue
                    elif not any(abs(c[k]-wall[end][k])<TOL and abs(circle.Radius()-r)<TOL
                                 for end,r in zip(("lo","hi"),wall["radii"])):
                        continue
                    a,b=AXES[k]
                    if max(abs(wall["origin"][j]-c[j]) for j in (a,b))>TOL:
                        continue
                    other=next(i for i in pair if i!=wall["id"])
                    phase=math.atan2(p[b]-c[b],p[a]-c[a])
                    wall["rims"].append(dict(edge=e,neighbor=other,level=rnd(c[k]),angle=phase-(u-t)/2,sweep=u-t))
        for i,j in combinations(pair,2):
            a,b=records[i],records[j]
            a["adj"].append(j)
            b["adj"].append(i)
            rel="shared"
            if a["type"]==b["type"]=="plane":
                dp=abs(dot(a["normal"],b["normal"]))
                rel="normal" if dp<1e-5 else "parallel" if dp>.99999 else "inclined"
            links.append([i,j,e,rel])
    for f in records:
        f["adj"]=sorted(set(f["adj"]))
    endpoints=[indices(edges.FindKey(i+1),TopAbs_VERTEX,vertices) for i in range(edges.Extent())]
    points=[vec(BRep_Tool.Pnt_s(TopoDS.Vertex_s(vertices.FindKey(i+1))).Coord()) for i in range(vertices.Extent())]
    straight=[i for i,ids in enumerate(endpoints) if len(ids)==2 and
              BRepAdaptor_Curve(TopoDS.Edge_s(edges.FindKey(i+1))).GetType()==GeomAbs_Line]
    return dict(edges=edges.Extent(),faces=records,links=links,points=points,straight=straight,
                endpoints=endpoints,
                vertexCount=vertices.Extent())


def cylinders(faces):
    groups=defaultdict(list)
    for f in faces:
        if f["type"]!="cylinder" or f["axis"] is None:
            continue
        k=f["axis"]
        x,y=AXES[k]
        o=f["origin"]
        groups[(k,o[x],o[y],f["radius"],f["inward"],f["lo"][k],f["hi"][k])].append(f)
    for key,parts in groups.items():
        k,x,y,r,internal,lo,hi=key
        center=[0.,0.,0.]
        center[AXES[k][0]],center[AXES[k][1]],center[k]=x,y,rnd((lo+hi)/2)
        if hi-lo>TOL and r>TOL:
            yield dict(axis=k,center=center,lo=lo,hi=hi,r=r,inside=internal,faces=[p["id"] for p in parts],
                       full=closed([(p["angle"],p["sweep"]) for p in parts]))
