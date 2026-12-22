"""Assemble a file:// comparison with relative links and local measurement data."""
import argparse
import csv
import json
from pathlib import Path
import shutil
import re
from collections import Counter
from tools.benchmark import assess

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"out"
DIRECTORIES={"1.0":["r3","v1.0"],"1.1":["v1.1"],"1.2":["v1.2"],"1.3":["v1.3-final"]}


def read(p):
    return json.loads(p.read_bytes()) if p.is_file() else {}


def collect(path,version):
    t=read(path)
    base=path.parent
    qa=t.get("quality",{})
    core=read(base/"core.json") or t
    reopened=read(base/"reopened.json")
    facts,scope=assess(t,version=="1.0")
    checks=[x for x in facts if len(x["target"])==2]
    features=[x for x in facts if len(x["target"])==3]
    native=sum(t.get("nativeKinds",{}).values())
    count=t.get("dimensions")
    ok=lambda seq:sum(c["status"]=="ok" for c in seq)
    missed=sum(c["status"]=="miss" for c in checks)
    wrong=sum(c["status"]=="wrong" for c in checks)
    issues=[]
    if not count:
        issues.append("无实体" if t.get("state")=="no_brep" or "可量测的实体" in t.get("message","") else "出图失败")
    if qa.get("conflicts"):issues.append("标注冲突")
    if qa.get("missing"):issues.append("缺项或待排")
    if qa.get("review"):issues.append("结构复核")
    if qa.get("reference"):issues.append("尺寸链")
    if t.get("projectionFallback"):issues.append("投影回退")
    if scope["axisJudgement"] is False:issues.append("选向待复核")
    if missed:issues.append("真值漏项")
    if wrong:issues.append("真值不符")
    if core.get("state")=="host_error":issues.append("宿主失败")
    if reopened.get("crossings") or core.get("host_cross"):issues.append("引线交叉")
    prefix="../"+base.relative_to(OUT).as_posix()+"/"
    reason=(t.get("message") or core.get("message") or "").splitlines()
    return dict(version=version,id=t["id"],source=t["source"],sha=t["sha256"],requested=t["request"],axis=t.get("axis"),
        type=t.get("type"),state=t["state"],pages=t.get("pages"),dimensions=count,
        nativeRatio=(native/count if count and native else 1 if count and version=="1.0" else None),
        seconds=t.get("seconds"),cached=t.get("cache"),sectionCount=t.get("sections"),features=qa.get("features",sum(t["features"].values()) if isinstance(t.get("features"),dict) else None),
        candidates=qa.get("candidateTotal"),drawn=qa.get("candidateDrawn"),pending=t.get("deferred"),issues=issues,
        duplicates=qa.get("duplicate"),missing=qa.get("missing"),collisions=qa.get("conflicts"),
        labels=qa.get("overlaps"),outside=qa.get("outside"),cross=core.get("host_cross"),reopenedCross=reopened.get("crossings"),
        paperCross=qa.get("leaders"),review=qa.get("review"),featurePassed=ok(features),featureChecks=len(features),
        checked=len(checks),matched=ok(checks),missed=missed if checks else None,wrong=wrong if checks else None,
        accuracy=ok(checks)/(len(checks)-missed) if len(checks)>missed else None,
        coverage=ok(checks)/len(checks) if checks else None,**scope,
        reopenedError=reopened.get("max_error"),nativeTypes=t.get("nativeKinds"),
        dwgState="已重开" if reopened else "已生成" if (base/"sheet.dwg").exists() else None,
        error=reason[-1] if reason else None,hostError=core.get("max_error"),
        drawings={e:prefix+"sheet."+e for e in ["svg","dxf","pdf","dwg"] if (base/("sheet."+e)).exists()})


def run():
    parser=argparse.ArgumentParser()
    parser.add_argument("--version",default="v2.0-product")
    parser.add_argument("--name",default="compare-product")
    args=parser.parse_args()
    assert all(re.fullmatch("[a-z0-9.-]+",k) for k in (args.name,args.version))
    dirs={**DIRECTORIES,"2.0":[args.version]}
    folder=OUT/args.name
    folder.mkdir(parents=True,exist_ok=False)
    data={}
    flat=[]
    for version,subdirs in dirs.items():
        for d in subdirs:
            for p in sorted((OUT/("public-step-"+d)).glob("cases/*/test.json")):
                r=collect(p,version)
                rows=data.setdefault(r["id"],{})
                assert version not in rows
                assert all(v["sha"]==r["sha"] and v["requested"]==r["requested"] for v in rows.values()),r["id"]
                rows[version]=r
                flat.append(r)
    for row in flat:


        if row["type"]=="unclassified":
            row["type"]="未分类"
    for records in data.values():
        for r in records.values():
            if records.get("1.0",{}).get("axis") and r.get("axis") and records["1.0"]["axis"]!=r["axis"]:
                r["issues"].append("选向变化")
    fields=[k for k in flat[0] if k!="drawings"]
    with (folder/"metrics.csv").open("w",newline="",encoding="utf-8-sig") as stream:
        writer=csv.DictWriter(stream,fieldnames=fields,extrasaction="ignore")
        writer.writeheader()
        for r in flat:
            writer.writerow({**r,"issues":" / ".join(r["issues"])})
    with (folder/"checks.csv").open("w",newline="",encoding="utf-8-sig") as stream:
        writer=csv.writer(stream)
        writer.writerow(["版本","案例","真值类型","检查项","设计输入","观测值候选","结果"])
        for v,locations in dirs.items():
            for sub in locations:
                for p in sorted((OUT/("public-step-"+sub)).glob("cases/REF-*/test.json")):
                    for c in assess(read(p), v=="1.0")[0]:
                        t=c["target"]
                        writer.writerow([v,p.parent.name,"尺寸" if len(t)==2 else "特征"," / ".join(t[:-1]),t[-1],str(c["found"]),c["status"]])
    (folder/"observations.js").write_text("window.OBSERVATIONS="+json.dumps(data,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    shutil.copyfile(ROOT/"tools/comparison.html",folder/"index.html")
    print(len(data),"cases",len(flat),"records")
    for v in dirs:
        items=[r for r in flat if r["version"]==v]
        print(v,len(items),sum(bool(r["dimensions"]) for r in items),
              {k:sum(r[k] or 0 for r in items) for k in ("dimensions","features","matched","checked","wrong","missed","scopeExpected","scopeFound","scopeMatched","axisJudgement","collisions","cross")},
              Counter(r["dwgState"] for r in items))


if __name__=="__main__":
    run()
