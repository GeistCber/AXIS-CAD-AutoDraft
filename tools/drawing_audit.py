"""Read actual PDF text boxes with PyMuPDF and independently check native DXF rays."""
from pathlib import Path
from collections import Counter
from math import atan2,degrees,hypot
import json,re,sys
import gc
def read(p):return json.loads(p.read_bytes())
def paper(folder):
    import fitz
    clips=[];crowd=[];angles=[];words=0
    with fitz.open(folder/'sheet.pdf') as doc:
        for i,page in enumerate(doc,1):
            spans=[]
            for b in page.get_text("dict",flags=0,clip=fitz.INFINITE_RECT())["blocks"]:
                for l in b.get("lines",[]):
                    rotation=round(degrees(atan2(*reversed(l["dir"]))),4)
                    for s in l["spans"]:
                        tx=s["text"].strip()
                        if not tx:continue
                        words+=1
                        rect=fitz.Rect(s["bbox"])
                        if not page.rect.contains(rect):clips.append((i,tx))
                        if re.fullmatch(r'\(?\d+([.]\d+)?°\)?',tx):angles.append((i,tx,rotation))
                        for u,v in spans:
                            overlap=(rect&v).get_area()
                            if overlap>.30*min(rect.get_area(),v.get_area()):crowd.append([i,tx,u])
                        spans.append((tx,rect))
        return folder.name,dict(pages=len(doc),spans=words,outside=clips,pairs=crowd,angles=angles)
def native(folder,doc=None):
    if doc is None:
        import ezdxf
        doc=ezdxf.readfile(folder/"sheet.dxf")
    e=read(folder/"engineering.json")
    wanted={d["id"]:d for d in e["native"]}
    kinds=Counter();ang=[];errors=[]
    for dim in doc.modelspace().query("DIMENSION"):
        kinds[dim.dimtype]+=1
        tags=dim.get_xdata('AXIS')
        uid=tags[0].value
        d=wanted.pop(uid,None)
        if not d or dim.dxf.layer!='AX_DIM' or tags[1].value!=d["fid"] or not dim.has_xdata("AXIS_BREP"):
            errors.append((uid,"link"));continue
        v=dim.get_measurement()
        if dim.dimtype==6:v=abs(v[1 if dim.dxf.dimtype&64==0 else 0])
        if abs(v-d['value'])>.0002:errors.append((uid,"value",v,d["value"]))
        if dim.dimtype==5:
            z=dim.dxf
            a=z.defpoint2-z.defpoint4;b=z.defpoint3-z.defpoint4
            diff=abs(degrees(atan2(a.x*b.y-b.x*a.y,a.x*b.x+a.y*b.y)))
            rot=z.get("text_rotation",0)
            ang.append((uid,diff,d['value'],rot,min(a.magnitude,b.magnitude)))
            if abs(diff-d['value'])>.0002 or min(a.magnitude,b.magnitude)<1e-6:errors.append((uid,"rays"))
    return folder.name,dict(n=sum(kinds.values()),kinds=dict(kinds),errors=errors,absent=list(wanted),
                        assoc=len(doc.objects.query("DIMASSOC")),angles=ang)
if __name__=="__main__":
    base=Path('out/public-step-v3.'+(sys.argv[2] if len(sys.argv)>2 else "full"))
    files=sorted(p.parent for p in (base/"cases").glob("*/sheet.pdf"))
    rows={}
    for i,folder in enumerate(files):
        key,result=dict(paper=paper,native=native)[sys.argv[1]](folder)
        rows[key]=result
        gc.collect()
        if i%40==0:print(i,key,flush=True)
    (base/(sys.argv[1]+'-check.json')).write_text(json.dumps(rows,ensure_ascii=False),encoding="utf8")
    print(sys.argv[1],len(rows),{k:sum(len(v[k]) if type(v[k])==list else v[k] for v in rows.values())for k in next(iter(rows.values()))if k!='kinds'})
