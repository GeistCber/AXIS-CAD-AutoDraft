"""Independent face, depth and target checks against STEP cache and hostile edits.

Run python -m tools.check_witness VERSION [VERSION ...] after tools.regress --fresh.
Use only the local cache for the exact input hashes and extractor revision.
"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import re

from engine.sheet import Sheet
from engine.witness import attach
from engine.cadlinks import proof,members
from tools.regress import CACHE, DIGEST, cases


def require_rejection(book, dim, key, changed):
    old=dim[key]
    dim[key]=changed
    try:
        attach(book)
        assert dim["witness"]["issues"],(dim["id"],key,"bad witness accepted")
    finally:
        dim[key]=old
        attach(book)


def check_book(data,name):
    f={r["id"]:r for r in data["features"]}
    faces=data["topology"]["faces"]
    links={edge:{a,b} for a,b,edge,_ in data["topology"]["links"]}
    def check_contact(dim):
        w=dim["witness"]
        assert len(proof(dim))+sum(len(key)+5 for key in members(dim))<=14500
        for key,axis in w["axes"].items():
            for end,contacts in enumerate(axis["rimContacts"]):
                for edge,face,kind in contacts:
                    assert face in links[edge] and set(f[key]["faces"]) & links[edge]
                    assert faces[face]["type"]==kind
                    if kind!="plane":
                        assert face not in axis["ends"][end]
                for face in axis["ends"][end]:
                    assert faces[face]["type"]=="plane" and faces[face]["axis"]==axis["axis"]
                    assert abs(faces[face]["center"][axis["axis"]]-axis["limits"][end])<.001
    for mode in ("classic","standard"):
        book=Sheet(data,name,"AX-CHECK",options=dict(mode=mode))
        group_dims=[]
        for dim in book.dims:
            w=dim["witness"]
            assert w["faces"] and not w["issues"],(name,dim["id"],w["issues"])
            assert set(w["members"])==set(w["byFeature"]) and set(dim["refs"])<=set(w["members"])
            check_contact(dim)
            if "outlineAxis" in dim:
                k=dim["outlineAxis"]
                assert f[dim["fid"]]["type"]=="外形" and all(w["ends"])
                assert abs(max(faces[i]["hi"][k] for i in w["ends"][1])
                           -min(faces[i]["lo"][k] for i in w["ends"][0])-dim["value"])<.001
                continue
            assert f[dim["fid"]]["type"]!="外形"
            if dim.get("group"):
                group_dims.append(dim)
                g=next(g for g in book.groups if g["id"]==dim["group"])
                assert set(w["faces"])==set(g["faces"])
                target=f[dim["fid"]]
                if "PCD" in dim["prefix"]:
                    assert target["type"]=="孔阵列"
                else:
                    # Verify against the actual arrow's XY centre, not feature order.
                    x,y=dim["center"]
                    for idx in target["faces"]:
                        surf=faces[idx]
                        assert surf["type"]=="cylinder" and surf["inward"] and surf["axis"]==2
                        assert abs(2*surf["radius"]-dim["value"])<.001
                        assert math.dist(((x-111)/book.scale,(123-y)/book.scale),surf["origin"][:2])<.001
        if group_dims:
            require_rejection(book,group_dims[0],"fid","F0001")
            for dim in group_dims:
                if "PCD" in dim["prefix"]:
                    continue
                others=[ref for ref in dim["refs"][1:] if f[ref].get("hole")]
                if others:
                    cx,cy=f[others[0]]["position"][:2]
                    require_rejection(book,dim,"center",[111+cx*book.scale,123-cy*book.scale])
                    # Same radius but a different B-Rep cylinder must not pass.
                    target=f[dim["fid"]]
                    original=target["faces"]
                    try:
                        target["faces"]=f[others[0]]["faces"]
                        attach(book)
                        assert dim["witness"]["issues"],"wrong B-Rep wall accepted"
                    finally:
                        target["faces"]=original
                        attach(book)
                    break
        for dim in book.dims:
            if dim.get("sectionGroup"):
                section=data["section"]
                try:
                    data["section"]=[]
                    attach(book)
                    assert dim["witness"]["issues"],"section with no wall traces accepted"
                finally:
                    data["section"]=section
                    attach(book)
                break
    for d in book.plan+book.tabulated+book.covered+book.deferred:
        assert not d["witness"]["issues"],(name,d["id"],d["witness"]["issues"])
        check_contact(d)
    sections=[d for d in book.overview if d.get("sectionGroup")]
    if sections:
        svg="".join(book.pages[0].svg())
        byid={d["id"]:d for d in book.dims}
        from engine.sheet import fmt
        for d in sections:
            assert d["reference"] and byid[d["id"]]["reference"]
            assert byid[d["derivedFrom"][0]]["fid"]==d["fid"]
            assert ">(Ø"+fmt(d["value"])+")</text>" in svg
        hide={d["derivedFrom"][0]:{"hide":True} for d in sections}
        unique=Sheet(data,name,"AX-UNIQUE",options=dict(mode="standard",edits=hide))
        native={d["id"]:d for d in unique.dims}
        for d in unique.overview:
            if d.get("sectionGroup"):
                assert not d["reference"] and not d["derivedFrom"] and d["category"]=="孔系"
                assert not native[d["id"]]["reference"]
                assert ">Ø"+fmt(d["value"])+"</text>" in "".join(unique.pages[0].svg())
    expected={"REF-blind":("盲孔深",12.0,"cap"),"REF-counter":("沉孔深",6.0,"shoulder")}
    if name in expected:
        label,target,bottom=expected[name]
        d=next(d for d in book.plan if d["label"]==label)
        source=f[d["fid"]]
        evidence=source["depthFaces"]
        e,b=(faces[evidence[k]] for k in ("entry","bottom"))
        assert evidence["kind"]==bottom
        assert e["axis"]==b["axis"]==source["axis"] and e["type"]==b["type"]=="plane"
        assert abs(abs(e["center"][e["axis"]]-b["center"][b["axis"]])-target)<.001
        assert abs(d["value"]-target)<.001 and {e["id"],b["id"]}==set().union(*d["witness"]["ends"])
        try:
            source["depthVerified"]=False
            attach(book)
            assert d["witness"]["issues"]
        finally:
            source["depthVerified"]=True
            attach(book)
    return len(book.dims)


def main(versions):
    assert __debug__ and all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]+",v) for v in versions)
    count=total=0
    for name,path,axis,_ in cases():
        if name not in ("gt","gt-small") and not name.startswith("REF-"):
            continue
        key=DIGEST+hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]+axis
        found=next((CACHE/v/key/"part.json" for v in versions if (CACHE/v/key/"part.json").exists()),None)
        assert found,(name,"current cache missing")
        n=check_book(json.loads(found.read_bytes()),name)
        print(name,n,flush=True)
        count+=1
        total+=n
    print("Checked",count,"STEP inputs,",total,"standard native dimensions")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("versions",nargs="+")
    main(parser.parse_args().versions)
