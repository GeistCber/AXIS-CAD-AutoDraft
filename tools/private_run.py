"""Run a browser check or demo recording on loopback without changing the live AXISIN target.
Usage: .venv/Scripts/python tools/private_run.py interface.py
The browser child uses the system Python with Playwright and PyMuPDF installed.
"""
from pathlib import Path
import sys,os,subprocess,threading,tempfile,shutil
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app import server

if __name__=="__main__":
    assert sys.argv[1] in ("interface.py","capture_demo.py","engineering_ui.py","desktop_web.py","experience.py")
    base=ROOT/".cache"/"client"
    base.mkdir(exist_ok=True,parents=True)
    server.OUT=Path(tempfile.mkdtemp(prefix="exports_",dir=base))
    server.UPLOAD=base/"uploads"
    server.UPLOAD.mkdir(exist_ok=True)
    # The STEP cache is keyed by file contents and the version of the kernel.
    http=server.ThreadingHTTPServer(("127.0.0.1",0),server.Handler)
    port=http.server_port
    thread=threading.Thread(target=http.serve_forever,daemon=True)
    thread.start()
    try:
        print("Test session",port,server.OUT,flush=True)
        python=os.environ.get("AXIS_UI_PYTHON") or shutil.which("python")
        cmd=[python,"-E","-X","utf8","-u",str(ROOT/"tools"/sys.argv[1]),*sys.argv[2:]]
        result=subprocess.run(cmd,env={**os.environ,"AXIS_TEST_ART":str(base/"ui"),"AXIS_PORT":str(port)},cwd=ROOT)
    finally:
        http.shutdown()
        http.server_close()
        server.workers.shutdown()
    sys.exit(result.returncode)

