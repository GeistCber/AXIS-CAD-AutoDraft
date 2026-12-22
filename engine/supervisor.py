"""One disposable OCCT worker per job. A stalled native call cannot block cancellation."""
import time,subprocess,os,sys
from pathlib import Path

def compute(path,folder,axis,root,cancel=None):
    cmd=[sys.executable,"-m","engine.geometry",str(path),str(folder),axis]
    marker=folder/"active-view"
    marker.unlink(missing_ok=True)
    with subprocess.Popen(cmd,cwd=root,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
            env={**os.environ,"PYTHONUTF8":"1"},creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as proc:
        start=time.monotonic()
        while True:
            try:
                stdout,stderr=proc.communicate(timeout=.4)
                return subprocess.CompletedProcess(cmd,proc.returncode,stdout,stderr)
            except subprocess.TimeoutExpired:
                reason=None
                if cancel and cancel.is_set():reason="已取消模型分析"
                elif time.monotonic()-start>300:reason="整体运算超时 300 s"
                else:
                    try:
                        if time.time()-marker.stat().st_mtime>65:reason="精确消隐超时 65 s，视向 "+marker.read_text()
                    except OSError:pass
                if reason:
                    proc.kill()
                    proc.communicate()
                    raise TimeoutError(reason)
