"""Package committed sources, checked software and local reports. Never push the result."""
import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT).strip().decode()


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def copy(src,dest):
    assert src.is_file() and not dest.exists()
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(src,dest)
    assert sha(src)==sha(dest)


def archive(folder,revision):
    resolved=folder.resolve()
    assert not resolved.exists() and ROOT/"交付" in resolved.parents
    root=resolved
    commit=git("rev-parse","--verify",revision+"^{commit}")
    assert git("rev-parse","HEAD")==commit
    assert not git("status","--porcelain")
    root.mkdir(parents=True)
    source=root/"source.zip"
    git("archive","--format=zip","--output="+str(source),commit)
    with zipfile.ZipFile(source) as z:
        assert not z.testzip()
        assert all(not Path(n).is_absolute() and ".." not in Path(n).parts for n in z.namelist())
        z.extractall(root)
    for f in ("Axis.Start.exe","Axis.Start.exe.config","Axis.AutoCAD.dll"):
        copy(ROOT/"bin/Release"/f,root/"bin/Release"/f)
    assert sha(root/"bin/Release/Axis.AutoCAD.dll")==sha(ROOT/"out/desktop-live-wide3/bin/Release/Axis.AutoCAD.dll")
    for p in (ROOT/".cache/originals").glob("*.step"):
        copy(p,root/"练习样件"/"原创"/p.name)
    for p in (ROOT/"out/compound-checked").glob("*.step"):
        copy(p,root/"练习样件"/"原创"/p.name)
    assert len(list((root/"练习样件/原创").glob("*.step")))==29
    # Include local review evidence and relative links, without copying source CAD or upload caches.
    comparison=ROOT/"out/compare"
    shutil.copytree(comparison,root/"out/compare")
    data=json.loads((comparison/"observations.js").read_text("utf-8").split("=",1)[1])
    assert len(data)==91
    count=0
    for records in data.values():
        for row in records.values():
            for rel in row["drawings"].values():
                orig=(comparison/rel).resolve()
                assert orig.is_relative_to(ROOT/"out") and orig.suffix in (".pdf",".svg",".dxf",".dwg")
                copy(orig,root/orig.relative_to(ROOT))
                count+=1
                if orig.suffix==".dwg" and row["version"]=="2.0":
                    for name in ("test.json","holes.csv","engineering.json","reopened.json"):
                        copy(orig.with_name(name),root/orig.with_name(name).relative_to(ROOT))
    for name in ("desktop-v20-final/cases","desktop-live-wide3/out"):
        base=ROOT/"out"/name
        for p in base.glob("*/*.png"):
            if p.name!="failed.png":
                copy(p,root/p.relative_to(ROOT))
    for p in (ROOT/"out/desktop-v20-final/cases").glob("*/web.json"):
        copy(p,root/p.relative_to(ROOT))
    for p in (ROOT/".cache/client/ui/v20-verified").glob("*.png"):
        copy(p,root/"out/guide"/p.name)
    for name in ("live.tsv","cases.tsv"):
        copy(ROOT/"out/desktop-live-wide3"/name,root/"out/desktop-live-wide3"/name)
    for p in (ROOT/"out/compound-checked").glob("*/sheet.*"):
        copy(p,root/p.relative_to(ROOT))
    git("bundle","create",str(root/"AXIS.bundle"),"--all")
    git("bundle","verify",str(root/"AXIS.bundle"))
    (root/"build.json").write_text(json.dumps(dict(commit=commit,revision=revision,filesLinked=count,
        localReviewOnly=True,baseline=git("rev-parse","v1.0.0-step-hole-auto-annotation^{}")),indent=2),encoding="utf-8")
    files=sorted(p for p in root.rglob("*") if p.is_file())
    with (root/"SHA256SUMS").open("x",encoding="utf-8",newline="\n") as fp:
        for file in files:
            fp.write(sha(file)+"  "+file.relative_to(root).as_posix()+"\n")
    print(commit,len(files),"files",count,"linked drawings","manifest",sha(root/"SHA256SUMS"))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    parser.add_argument("revision")
    args=parser.parse_args()
    assert __debug__
    archive(args.folder,args.revision)
