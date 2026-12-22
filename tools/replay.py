"""Re-run drafting against the same measured solids to check post-recognition metadata changes."""
import argparse
import json
import hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from tools import regress


def run(dest):
    base=regress.ROOT/"out/public-step-v2.0-final"
    regress.CACHE=regress.CACHE/"v2.0-final"
    args=SimpleNamespace(base=dest,fresh=False,mode="standard",version="replay")
    tasks=list(regress.cases())
    assert len(tasks)==91
    dest.mkdir(exist_ok=False,parents=True)

    def check(task):
        name,source,axis,expected=task
        orig=base/"cases"/name
        test=json.loads((orig/"test.json").read_bytes())
        assert hashlib.sha256(source.read_bytes()).hexdigest()==test["sha256"]
        assert test["request"]==axis
        current=regress.evaluate(task,args)
        assert current["state"]==test["state"],(name,current.get("message"))
        if current["state"]=="no_brep":
            return 0
        assert current["cache"] and current["values"]==test["values"]
        for field in ("axis","features","checks","nativeKinds","quality","pages"):
            assert current[field]==test[field],(name,field)
        target=dest/"cases"/name
        for file in ("sheet.svg","holes.csv"):
            assert (orig/file).read_bytes()==(target/file).read_bytes(), (name,file)
        result=json.loads((target/"engineering.json").read_bytes())
        links=result.pop("relationships")
        assert result==json.loads((orig/"engineering.json").read_bytes()),name
        return len(links)
    with ThreadPoolExecutor(max_workers=2) as pool:
        counts=list(pool.map(check,tasks))
    print(len(counts),"tasks. Unchanged drawings, values, QA and tests.",sum(counts),"review relationships.")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("dest",type=Path)
    assert __debug__
    run(p.parse_args().dest)
