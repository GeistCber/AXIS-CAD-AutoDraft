"""Render the four local models and original fixtures with an unmodified, detached V1.0 checkout."""
import argparse
import subprocess
import json
import time
import hashlib
from pathlib import Path
import sys


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("worktree",type=Path)
    args=parser.parse_args()
    base=args.worktree.resolve()
    root=Path(__file__).resolve().parents[1]
    def git(*cmd):
        return subprocess.check_output(["git","-C",str(base),*cmd]).decode().strip()
    assert git("rev-parse","HEAD")==git("rev-parse","v1.0.0-step-hole-auto-annotation^{}")
    assert not git("status","--porcelain","--","engine")
    sys.path.insert(0,str(base))
    from engine import geometry
    from engine.sheet import Sheet
    from engine.export import export
    import ezdxf
    assert Path(geometry.__file__).resolve().is_relative_to(base)
    models={"gt":"samples/gt.step","gt-small":"samples/gt (1).step","TEN":"练习样件/TEN.step","AX-160":"samples/AX-160.step"}
    for key in json.loads((root/"tools/truth.json").read_bytes()):
        models["REF-"+key]=".cache/originals/"+key+".step"
    for name,file in models.items():
        folder=root/"out/public-step-v1.0/cases"/name
        path=root/file
        if folder.exists():
            if not (folder/"test.json").exists():
                raise ValueError("Incomplete output "+name)
            continue
        folder.mkdir(parents=True,exist_ok=False)
        t=time.perf_counter()
        result=dict(id=name,request="auto",source=path.name,version=git("rev-parse","HEAD"),
                    sha256=hashlib.sha256(path.read_bytes()).hexdigest(),parsed=False)
        try:
            data=geometry.process(str(path),root/".cache/reference"/name,progress=lambda m:None)
            result.update(parsed=True,axis=data["axis"],size=data["size"])
            sheet=Sheet(data,name,"AX-TEST")
            export(sheet,folder)
            dims=list(ezdxf.readfile(folder/"sheet.dxf").modelspace().query("DIMENSION"))
            assert len(dims)==len(sheet.dims)
            result.update(state="exported",pages=len(sheet.pages),dimensions=len(dims),
                          values=[d.get_measurement() for d in dims],pcd=[d.get_measurement() for d in dims if "PCD" in d.dxf.text])
        except Exception as error:
            result.update(state="error",message=str(error)[:150])
        result["seconds"]=round(time.perf_counter()-t,3)
        (folder/"test.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
        print(name,result["state"],result.get("dimensions"),flush=True)


if __name__=="__main__":
    main()
