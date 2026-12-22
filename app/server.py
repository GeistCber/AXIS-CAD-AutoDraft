"""Loopback-only host for the AXIS desk. STEP translation runs in a disposable worker."""
import concurrent.futures
import gzip
import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import traceback
import uuid
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine.sheet import Sheet,ratio
from engine.export import export

WEB=ROOT/"app"/"web"
CACHE=ROOT/".cache"/"models"
UPLOAD=ROOT/".cache"/"uploads"
OUT=ROOT/"out"
for folder in (CACHE,UPLOAD,OUT):
    folder.mkdir(parents=True,exist_ok=True)

SAMPLES=[dict(id=k,file=f,title=t,code=c) for k,f,t,c in [
    ("ax","AX-160.step","精密定位法兰","AX-160"),
    ("large","gt.step","九向径向壳体","GT-901"),
    ("small","gt (1).step","多向散热孔座","GT-302")] if (ROOT/"samples"/f).exists()]
AXES=["auto","X","-X","Y","-Y","Z","-Z"]
ENGINE_ID=hashlib.sha256(b"".join((ROOT/"engine"/f).read_bytes() for f in sorted(p.name for p in (ROOT/"engine").glob("*.py")))).digest()
jobs={}
workers=concurrent.futures.ThreadPoolExecutor(max_workers=1)
lock=threading.Lock()
export_lock=threading.Lock()
cancels={}
current={"ticket":None,"key":None,"revision":None}

def invalidate(key):
    with lock:
        current.update(ticket=uuid.uuid4().hex,key=key,revision=None)
        return current["ticket"]


def worker(path,key,axis):
    folder=CACHE/key
    def stage(msg,**kwargs):
        jobs[key]={"message":msg,**kwargs}
    stage("读取 STEP 文件")
    try:
        from engine.supervisor import compute
        result=compute(path,folder,axis,ROOT,cancels[key])
        if result.returncode:
            err=result.stderr.decode("utf8","replace").strip().splitlines()
            detail=err[-1][12:] if err and err[-1].startswith("ValueError: ") else "解析失败，请使用完整的单实体 STEP 文件"
            stage(detail,error=True)
            return
        if cancels[key].is_set():raise TimeoutError("已取消模型分析")
        (folder/"ready").write_text(hashlib.sha256((folder/"part.json").read_bytes()).hexdigest(),encoding="ascii")
        stage("投影完成",ready=True)
    except TimeoutError as err:
        stage(str(err),error=True)
    except Exception:
        traceback.print_exc()
        stage("无法启动几何内核，请检查运行环境",error=True)


def source_path(source):
    if not isinstance(source,str):
        raise ValueError("模型来源无效")
    path=next((ROOT/"samples"/s["file"] for s in SAMPLES if s["id"]==source),None)
    if path is None and re.fullmatch("[0-9a-f]{32}",source):
        path=UPLOAD/(source+".step")
    if not path or not path.is_file():
        raise ValueError("模型不存在")
    return path


def prepare(source,axis):
    if axis not in AXES:
        raise ValueError("请选择主视方向")
    path=source_path(source)
    sha=hashlib.sha256(ENGINE_ID+axis.encode())
    with path.open("rb") as stream:
        while block:=stream.read(1024*1024):
            sha.update(block)
    key=sha.hexdigest()[:24]
    with lock:
        if (CACHE/key/"ready").is_file():
            jobs[key]={"ready":True}
        elif key not in jobs or jobs[key].get("error"):
            jobs[key]={"message":"等待几何内核"}
            cancels[key]=threading.Event()
            workers.submit(worker,path,key,axis)
    return key


def ready(key):
    if not re.fullmatch("[0-9a-f]{24}",key) or not (CACHE/key/"ready").is_file():
        raise ValueError("请先完成模型分析")
    return CACHE/key


def sheet_for(query):
    folder=ready(query["key"])
    content=(folder/"part.json").read_bytes()
    if hashlib.sha256(content).hexdigest()!=(folder/"ready").read_text(encoding="ascii"):
        raise ValueError("解析文件发生变化，需要重新导入")
    data=json.loads(content)
    if query.get("source"):
        src=source_path(query["source"])
        if data["sourceHash"]!=hashlib.sha256(src.read_bytes()).hexdigest():
            raise ValueError("STEP 与预览不一致，请重新导入")
    ids=query.get("ids")
    if ids is not None and (not isinstance(ids,list) or len(ids)>len(data["groups"]) or
                            not all(type(i)==int and 1<=i<=len(data["groups"]) for i in ids)):
        raise ValueError("孔段索引与当前零件不符，请重新选择")
    title=re.sub(r"[^\w .·()（）/+\-]","",str(query["title"]))[:20].strip()
    code=re.sub("[^a-zA-Z0-9._-]","",str(query["code"]))[:16].strip(".")
    if not code or not title:
        raise ValueError("请填写零件名称与图号，图号使用字母、数字、短横或下划线")
    sheet=Sheet(data,title,code,ids,bool(query.get("hidden")),bool(query.get("marked",True)),bool(query.get("centers",True)),query.get("engineering"))
    return sheet


from engine.admission import assess,receipt

def review_state(sheet):
    decision=assess(sheet)
    unique={}
    for x in decision["blocks"]:
        unique[(x["code"],x.get("fid"),x.get("id"),x["message"])]=x
    # One action restores both the depth constraint and its hidden control.
    # Preserve the full independent checks for inspection and DXF receipts.
    decision["checks"]=list(unique.values())
    hidden={d["fid"]:d for d in sheet.suppressed if d["label"] in ("盲孔深","沉孔深")}
    for key,r in list(unique.items()):
        d=hidden.get(r.get("fid"))
        if r["code"]=="depth" and d and any(x["code"]=="hiddenControl" and x.get("id")==d["id"] for x in unique.values()):
            del unique[key]
    decision["blocks"]=list(unique.values())
    for key in decision["domains"]:
        decision["domains"][key]=sum(x["domain"]==key for x in unique.values())
    return decision

def revision(sheet,key):
    state=[key,ENGINE_ID.hex(),sheet.data["sourceHash"],sheet.options,sheet.marked,sheet.hidden,
           sheet.centers,sheet.title,sheet.code,[g["id"] for g in sheet.groups],
           [(d["id"],d["value"]) for d in sheet.dims]]
    return hashlib.sha256(json.dumps(state,sort_keys=True,ensure_ascii=True,allow_nan=False).encode()).hexdigest()

class Rejected(ValueError):
    def __init__(self,message,details=None):
        self.details=details or {}
        super().__init__(message)

def save(sheet,q):
    key=q["key"]
    stamp=datetime.now().strftime("%Y%m%d-%H%M%S")
    token=sheet.code+"_"+stamp+"_"+uuid.uuid4().hex[:5]
    rev=revision(sheet,key)
    expected=dict(ticket=q.get("ticket"),key=key,revision=rev)
    def fresh():
        if q.get("revision")!=rev or not expected["ticket"] or current!=expected:
            raise Rejected("预览已过期或配置已改变，请重新复核",dict(code="stale",**assess(sheet)))
    with export_lock:
        with lock:fresh()
        verdict=review_state(sheet)
        if verdict["blocks"]:raise Rejected("存在阻断项，请先处理质检问题",verdict)
        temp=OUT/("."+token)
        dest=OUT/token
        export(sheet,temp)
        verdict=receipt(sheet,temp,rev)
        if verdict["blocks"]:raise Rejected("回读检查未通过",verdict)
        # A content-addressed receipt must exist before publishing the DXF.
        # Only replace the existing file after the final revision check.
        swap=OUT/("."+token+".dxf")
        shutil.copyfile(temp/"sheet.dxf",swap)
        with lock:
            fresh()
            if hashlib.sha256(swap.read_bytes()).hexdigest()!=verdict["sha256"]:
                raise Rejected("输出文件校验失败")
            for folder in (temp,OUT):
                approved=folder/"approved"
                approved.mkdir(exist_ok=True)
                tmp=approved/("."+token)
                shutil.copyfile(temp/"sheet.ok",tmp)
                os.replace(tmp,approved/(verdict["sha256"]+".ok"))
            temp.rename(dest)
            os.replace(swap,OUT/"latest.dxf")
    return dict(token=token,folder=str(dest),dims=len(sheet.dims),pages=len(sheet.pages),paper=sheet.paper,
                engineering=bool(sheet.quality),decision=verdict)


class Handler(BaseHTTPRequestHandler):
    def check(self):
        host="127.0.0.1:"+str(self.server.server_port)
        if self.headers.get("Host")!=host or self.headers.get("Origin","http://"+host)!="http://"+host:
            raise ValueError("仅允许本机工作台访问")

    def send(self,body,mime="application/json",attachment=None,status=200):
        if not isinstance(body,bytes):
            body=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type",mime)
        if attachment:
            self.send_header("Content-Disposition",'attachment; filename="'+attachment+'"')
        if len(body)>65536 and mime.startswith(("application/json","text/")) and "gzip" in self.headers.get("Accept-Encoding",""):
            body=gzip.compress(body,compresslevel=2)
            self.send_header("Content-Encoding","gzip")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'")
        self.end_headers()
        self.wfile.write(body)

    def get(self,path):
        if path=="/api/info":
            return self.send({"app":"AXIS-STEP-1","samples":SAMPLES})
        if path=="/api/health":
            return self.send({"app":"AXIS-STEP-1","root":str(ROOT),"layout":2})
        if path.startswith("/api/job/"):
            return self.send(jobs.get(path.split("/")[-1],{"error":True,"message":"任务已失效，请重新载入"}))
        if path.startswith("/api/mesh/"):
            folder=ready(path.split("/")[-1])
            return self.send((folder/"part.bin").read_bytes(),"application/octet-stream")
        m=re.fullmatch(r"/file/([a-zA-Z0-9_.-]+_\d{8}-\d{6}_[a-f0-9]{5})/(sheet\.(?:svg|pdf|dxf)|holes\.csv|engineering\.json|decision\.json)",path)
        if m:
            folder,name=m.groups()
            return self.send((OUT/folder/name).read_bytes(),"application/octet-stream",folder+"."+name.split(".")[1])
        page="index.html" if path=="/" else path[1:]
        if re.fullmatch(r"[a-zA-Z0-9_-]+\.(html|css|js|svg)",page) and (WEB/page).is_file():
            return self.send((WEB/page).read_bytes(),mimetypes.guess_type(page)[0] or "text/javascript")
        self.send({"error":"路径无效"},status=404)

    def post(self,path):
        size=int(self.headers.get("Content-Length",0))
        if self.headers.get("X-Axis")!="1" or not 0<size<=(64000000 if path=="/api/upload" else 262144):
            raise ValueError("文件为空或超过 64 MB")
        raw=self.rfile.read(size)
        if path=="/api/upload":
            if b"ISO-10303-21;" not in raw[:256].upper():
                raise ValueError("请导入 STEP 或 STP 单零件")
            source=hashlib.sha256(raw).hexdigest()[:32]
            with lock:
                dest=UPLOAD/(source+".step")
                if not dest.exists():
                    dest.write_bytes(raw)
            return self.send({"source":source})
        q=json.loads(raw)
        if path=="/api/view-review":
            from app.view_review import review
            data=json.loads((ready(q["key"])/"part.json").read_bytes())
            return self.send({"scores":review(data)})
        if path=="/api/pmi":
            src=source_path(q["source"])
            try:
                result=subprocess.run([sys.executable,"-m","app.pmi",str(src)],cwd=ROOT,
                    capture_output=True,timeout=120,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                record=next((line[9:] for line in result.stdout.splitlines() if line.startswith(b"AXIS_PMI ")),None)
                if result.returncode or not record:
                    raise ValueError("无法可靠读取语义 PMI，请人工核对源图")
                return self.send(json.loads(record))
            except subprocess.TimeoutExpired:
                raise ValueError("语义 PMI 读取超时，请人工核对")
        if path=="/api/prepare":
            key=prepare(q["source"],q["axis"])
            invalidate(key)
            return self.send({"key":key})
        if path=="/api/cancel":
            if q.get("key") in cancels:cancels[q["key"]].set()
            invalidate(None)
            return self.send(dict(cancelled=True))
        if path=="/api/preview":
            ticket=invalidate(q["key"])
            sheet=sheet_for(q)
            rev=revision(sheet,q["key"])
            with lock:
                if current["ticket"]==ticket:current["revision"]=rev
            meta={k:v for k,v in sheet.data.items() if k not in ("top","front","side","section","topology","cuts","extraViews")}
            from app.view_review import recommend_paper
            meta.update(recommendedSheet=recommend_paper(sheet.data),relationships=sheet.relations,overview=getattr(sheet,"overview",[]),coordinates=sheet.rows,quality=sheet.quality,notes=sheet.notes,paper=sheet.paper,hiddenDims=getattr(sheet,"suppressed",[]),
                        factor=sheet.scale,views=getattr(sheet,"views",[]),availableViews=["side",*sheet.data.get("extraViews",{})],
                        cutInfo=[{k:v for k,v in c.items() if k!="lines"} for c in sheet.data.get("cuts",[]) if c["lines"]],
                        covered=sheet.covered,tabulated=sheet.tabulated,deferred=getattr(sheet,"deferred",[]),plan=sheet.plan,datumInfo=sheet.datum,cut=bool(sheet.data["section"]),scale=ratio(sheet.scale*sheet.factor),dims=len(sheet.dims))
            meta.update(ticket=ticket,revision=rev,decision=review_state(sheet))
            meta["pageGroups"]=[[g["id"] for g in page.groups] for page in sheet.pages]
            pages=["".join(page.svg()) for page in sheet.pages]
            return self.send({"meta":meta,"svg":pages[0],"extra":pages[1:]})
        if path=="/api/export":
            return self.send(save(sheet_for(q),q))
        raise ValueError("无此操作")

    def dispatch(self,func):
        try:
            self.check()
            func(urlsplit(self.path).path)
        except (ConnectionAbortedError,BrokenPipeError,ConnectionResetError):
            pass
        except Rejected as err:
            self.send({"error":str(err),"decision":err.details},status=409)
        except (KeyError,TypeError,ValueError,FileNotFoundError) as err:
            self.send({"error":str(err) if isinstance(err,ValueError) else "参数无效或文件不存在"},status=400)
        except Exception:
            traceback.print_exc()
            self.send({"error":"操作失败，请检查输出文件是否被其他软件占用"},status=500)

    def do_GET(self):
        self.dispatch(self.get)

    def do_POST(self):
        self.dispatch(self.post)


def monitor_launcher(pid,http):
    import ctypes
    from ctypes import wintypes
    kernel=ctypes.windll.kernel32
    kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    parent=kernel.OpenProcess(0x100000,False,pid)
    if parent:
        kernel.WaitForSingleObject(parent,0xffffffff)
        kernel.CloseHandle(parent)
    http.shutdown()


if __name__=="__main__":
    port=int(os.environ.get("AXIS_PORT","18573"))
    http=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    url="http://127.0.0.1:"+str(port)+"/"
    print("AXIS",url,flush=True)
    if os.name=="nt" and "--parent" in sys.argv:
        pid=int(sys.argv[sys.argv.index("--parent")+1])
        threading.Thread(target=monitor_launcher,args=(pid,http),daemon=True).start()
    if "--open" in sys.argv:
        webbrowser.open(url)
    http.serve_forever()
