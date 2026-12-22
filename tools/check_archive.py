"""Read-only integrity check for an extracted, local AXIS delivery."""
from pathlib import Path
from zipfile import ZipFile
import argparse
import hashlib
import json
import subprocess


def check(folder):
    manifest = folder / "SHA256SUMS"
    seen = set()
    for line in manifest.read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        path = (folder / name).resolve()
        assert path.is_relative_to(folder) and path not in seen and path.is_file(), name
        seen.add(path)
        with path.open("rb") as fp:
            assert hashlib.file_digest(fp,"sha256").hexdigest() == digest, name
    meta = json.loads((folder/"build.json").read_bytes())
    assert meta["localReviewOnly"] and meta["filesLinked"] > 0
    with ZipFile(folder/"source.zip") as source:
        assert source.comment.decode() == meta["commit"]
        for entry in source.infolist():
            if entry.is_dir():
                continue
            path = (folder/entry.filename).resolve()
            assert path in seen and path.read_bytes() == source.read(entry), entry.filename
    refs = subprocess.check_output(["git","bundle","list-heads",str(folder/"AXIS.bundle")]).decode()
    assert meta["commit"] in refs and meta["baseline"] in refs
    if meta["revision"].startswith("v"):
        assert "refs/tags/"+meta["revision"] in refs
    for binary in ("Axis.AutoCAD.dll","Axis.Start.exe"):
        path = folder/"bin/Release"/binary
        assert path in seen and meta["binarySource"].encode("ascii") in path.read_bytes()
    assert hashlib.sha256((folder/"bin/Release/Axis.AutoCAD.dll").read_bytes()).hexdigest()==meta["pluginSHA256"]
    index = folder/"out/compare-product/observations.js"
    data = json.loads(index.read_text(encoding="utf-8").split("=",1)[1])
    files = [(index.parent / rel).resolve() for rows in data.values() for row in rows.values()
             for rel in row["drawings"].values()]
    assert len(files)==meta["filesLinked"] and set(files)<=seen
    assert len(data)==91 and sum(map(len,data.values()))==449
    print("Verified",meta["commit"],len(seen),"files,",len(files),"linked drawings, source, bundle and binary identities.")
    print("Manifest SHA256",hashlib.sha256(manifest.read_bytes()).hexdigest())


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",nargs="?",type=Path,default=Path.cwd())
    assert __debug__
    check(parser.parse_args().folder.resolve())
