"""Read-only manifest inputs, isolated work directories and independent drawing checks."""
import sys,json,os,hashlib,subprocess,time,gc
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
from types import SimpleNamespace
from tools import regress as R
from tools.engineering_truth import check,TARGETS

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(source,label,limit=3,scope="pilot"):
    version="eng-"+label
    base=R.ROOT/"out"/("public-step-v3."+label)
    base.mkdir(exist_ok=False,parents=True)
    args=SimpleNamespace(base=base,version=version,fresh=True,mode="standard")
    files=[source/f"out/public-step-v3.{s}/manifest.json" for s in ("hist","web")]+[source/"rerun.json"]
    dll=next(iter((R.ROOT/"bin/Release").glob("*AutoCAD*.dll")),None)
    info=dict(root=str(R.ROOT),commit=subprocess.check_output(["git","rev-parse","HEAD"]).decode().strip(),
        dll=digest(dll) if dll else None,engine={p.name:digest(p) for p in R.ROOT.glob("engine/*.py")})
    (base/"build.json").write_text(json.dumps(info),encoding="utf8")
    print(R.ROOT,info["commit"],info["dll"],flush=True)
    tasks=[]
    for ix,f in enumerate(files):
        for row in json.loads(f.read_bytes()):
            path=source/row["path"]
            name=row["id"]
            if scope=="pilot" and (ix==2 or name not in [*TARGETS,"gt-small","FTC10-A","STC10-B","REF-flange","REF-counter","REF-shaft","CTC05-B","CTC05-P","CD-base-plate"]):continue
            if scope not in ("pilot","all") and (ix==2 or name not in scope.split(",")):continue
            if ix==2:name="repeat-"+name
            h=digest(path)
            assert h==row["sha256"],name
            tasks.append((name,path,row.get("axis","auto"),h))
    tasks.sort(key=lambda t:(t[0] not in ("gt","gt-small"),t[0].startswith("repeat-")))
    assert len(set(t[0] for t in tasks))==len(tasks)
    (base/"manifest.json").write_text(json.dumps(tasks,default=str),encoding="utf8")
    def worker(task):
        if limit==1:
            # Free cyclic DXF block references before OCCT starts the next file.
            gc.collect()
            if sys.platform=="win32":
                import ctypes
                while True:
                    state=(ctypes.c_uint64*8)()
                    state[0]=64
                    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(state) or state[4]>2100*1024**2:break
                    time.sleep(3)
        r=R.evaluate(task,args)
        dst=base/"cases"/task[0]
        if (dst/"engineering.json").exists():
            e=json.loads((dst/"engineering.json").read_bytes())
            if r["state"]=="exported":
                # The original in-memory set was exported and measured by regress.evaluate.
                r["decision"]=json.loads((dst/"decision.json").read_bytes())["status"]
            r["semantic"]=check(task[0].removeprefix("repeat-"),e)
            r["problems"]=[q for q in e["quality"]["issues"] if q["level"] in ("error","conflict","missing")][:40]
        return r
    results=[]
    with ThreadPoolExecutor(limit) as ex:
        for ft in as_completed([ex.submit(worker,t) for t in tasks]):
            r=ft.result()
            results.append(r)
            if len(tasks)<60 or len(results)%20==0 or r["state"]!="exported":
                print(len(results),r["id"],r.get("dimensions"),r.get("pages"),len(r.get("problems",[])),[l for l,v,id in r.get("semantic",[]) if not id],r.get("message","")[-130:],flush=True)
            with (base/"evidence.jsonl").open("a",encoding="utf8") as out:print(json.dumps(r,ensure_ascii=False),file=out)
    print(Counter(r["state"] for r in results))
if __name__=="__main__":run(Path(sys.argv[1]),sys.argv[2],int(sys.argv[3]),sys.argv[4] if len(sys.argv)>4 else "pilot")
