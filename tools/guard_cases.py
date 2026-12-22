"""Fault injection on localhost. No access to the current production import target."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib import request,error
from threading import Thread,Event
from unittest.mock import patch
import time,sys,json,hashlib
from app import server
from engine import witness,quality,admission
from engine.sheet import Sheet

def read(p):return json.loads(p.read_bytes())

def run(label,version):
    root=Path("out")/label
    root.mkdir(exist_ok=False)
    batch=Path("out/public-step-v3."+version)
    paths={n:Path(p) for n,p,*_ in read(batch/"manifest.json")}
    server.OUT=root
    server.UPLOAD=root/"incoming"
    server.UPLOAD.mkdir()
    server.CACHE=root/"cache"
    server.CACHE.mkdir()
    class Handler(server.Handler):
        def log_message(self,*args):pass
    srv=server.ThreadingHTTPServer(("127.0.0.1",0),Handler)
    Thread(target=srv.serve_forever,daemon=True).start()
    def req(name,data):
        raw=data if isinstance(data,bytes) else json.dumps(data).encode()
        try:
            res=request.urlopen(request.Request(f"http://127.0.0.1:{srv.server_port}/api/"+name,raw,{"X-Axis":"1"}),timeout=120)
        except error.HTTPError as e:res=e
        return res.status,json.loads(res.read())
    def ok(name,d):
        status,result=req(name,d)
        assert status==200,result
        return result
    def start(name,axis="auto"):
        s=ok("upload",paths[name].read_bytes())["source"]
        k=ok("prepare",dict(source=s,axis=axis))["key"]
        return dict(key=k,source=s,axis=axis,code="QA",title="复核",engineering={"mode":"standard"})
    def wait(q):
        for _ in range(1500):
            state=server.jobs[q['key']]
            if state.get("error") or state.get("ready"):return state
            time.sleep(.1)
        raise TimeoutError(q["key"])
    def preview(q):
        meta=ok("preview",q)["meta"]
        q.update(ticket=meta["ticket"],revision=meta["revision"])
        return meta
    cases=[]
    def log(name,passed,**extra):
        print(name,passed,flush=True)
        cases.append(dict(name=name,passed=bool(passed),**extra))
        (root/"results.json").write_text(json.dumps(cases,ensure_ascii=False,indent=2),encoding="utf8")
    def latest():return admission.sha(root/"latest.dxf")
    q=start("CTC05-A")
    assert wait(q).get("ready")
    m=preview(q)
    target=next(d for d in m["plan"] if d["label"]=="端部半径")
    good=ok("export",q)
    old=latest()
    log("valid",old==good["decision"]["sha256"],hash=old)
    def reject(name,query):
        status,r=req("export",query)
        log(name,status==409 and latest()==old,http=status,reasons=[i["code"]for i in r.get("decision",{}).get("blocks",[])],hash=latest())
    reject("stale settings",dict(q,title="修改图名"))
    reject("no preview",dict(q,ticket=None))
    minus=dict(q,engineering=dict(mode="standard",edits={target["id"]:{"hide":True}}))
    alert=preview(minus)
    log("hidden not promoted",not any(x["id"]==target["id"] for x in alert["plan"]) and any(x["code"]=="hiddenControl" for x in alert["decision"]["blocks"]))
    reject("hidden direct API",minus)
    reject("late response",q)
    preview(q)
    # Delay only the first worker, after an actual export. A later preview
    # must invalidate it even when it has already written all staged files.
    waiting=Event();release=Event()
    actual=server.export
    def slow(*args):
        actual(*args);waiting.set();release.wait(30)
    with ThreadPoolExecutor(2) as ex:
        with patch.object(server,"export",slow):
            late=ex.submit(req,"export",q)
            assert waiting.wait(25)
            preview(minus)
            release.set()
            status,_=late.result()
            log("race with stale publish",status==409 and latest()==old,hash=latest())
        preview(q)
        rows=list(ex.map(lambda _:req("export",q),range(2)))
        log("parallel valid",all(s==200 for s,r in rows) and latest() in [r["decision"]["sha256"]for s,r in rows])
    old=latest()
    server.invalidate(None)
    reject("lost session ticket",q)
    log("bad input",req("upload",b"truncated")[0]==400 and latest()==old)
    cancel=start("REF-plate","-X")
    ok("cancel",cancel)
    state=wait(cancel)
    log("cancel",state.get("error") and "取消" in state.get("message","") and latest()==old,state=state)
    changed=start("REF-plate","X")
    assert wait(changed).get("ready")
    meta=preview(changed)
    log("next direction",meta["axis"]=="X" and latest()==old)
    restored=start("REF-counter")
    assert wait(restored).get("ready")
    preview(restored)
    dest=ok("export",restored)
    log("restored",latest()!=old and latest()==dest["decision"]["sha256"],hash=latest())
    def model(n):
        t=read(batch/"cases"/n/"test.json")
        path=next(Path(".cache/eval/eng-"+version).glob("*"+t["sha256"][:16]+t["request"]+"/part.json"))
        return Sheet(read(path),n,"CHECK",options={"mode":"standard"})
    def audit(book,name):
        book.quality={}
        witness.attach(book)
        book.quality=quality.inspect(book)
        errs=admission.assess(book)["blocks"]
        log(name,bool(errs),codes=sorted(set(x["code"]for x in errs)))
    b=model("CTC05-A")
    dim=next(d for d in b.plan if d["label"]=="端部半径")
    for key in ("a","b"):dim[key][0]+=41.275
    audit(b,"shift circular witness")
    b=model("QD-golden_oriented_slots")
    b.plan=[d for d in b.plan if "槽" not in d["label"]]
    audit(b,"delete slots")
    b=model("QD-golden_oriented_slots")
    b.tabulated.extend(b.plan)
    b.plan=[]
    audit(b,"table only")
    b=model("CTC05-A")
    x,y=[d for d in b.plan if d["label"]=="端部半径"][:2]
    x["fid"],x["refs"]=y["fid"],y["refs"]
    audit(b,"wrong equal radius")
    b=model("REF-flange")
    group=next(g for g in b.groups if len(g["members"])>2)
    group["members"].pop()
    audit(b,"lost group member")
    b=model("REF-plate")
    f=[f for f in b.data["features"] if f.get("hole")]
    u,v=next((u,v)for u in f for v in f if u!=v and u["params"]["dia"]==v["params"]["dia"])
    u["faces"],v["faces"]=v["faces"],u["faces"]
    audit(b,"exchange equal holes")
    srv.shutdown();srv.server_close();server.workers.shutdown()
    assert all(row["passed"]for row in cases)
if __name__=="__main__":run(*sys.argv[1:])
