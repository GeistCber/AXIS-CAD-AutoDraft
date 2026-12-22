"""Make itemized review ledgers; run only on the local, versioned test outputs."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

from engine.quality import role
from engine.sheet import fmt
from tools.regress import ROOT

BUCKETS={"dimensions":"附加原生","tabulated":"表列测量","covered":"已有记录","deferred":"待排或待核","hidden":"手动隐藏"}
INTENT={"required":"规则建议必要","reference":"参考","verify":"待确认","hidden":"手动隐藏"}


def read(path):
    return json.loads(path.read_bytes())


def keyed(data):
    rows=[(d["id"],(key,d)) for key in BUCKETS for d in data.get(key,[])]
    assert len(dict(rows))==len(rows)
    return dict(rows)


def table(path,header,rows):
    with path.open("x",encoding="utf-8-sig",newline="") as file:
        w=csv.writer(file)
        w.writerow(header.split())
        w.writerows(rows)


def rounded_spans(folder, data):
    """Note printed group spans without treating rounded bounds as proof."""
    import ezdxf
    spans=[d for d in data["deferred"] if d["label"]=="孔段跨度" and d["axis"]==2]
    if not spans:
        return {}
    model=ezdxf.readfile(folder/"sheet.dxf").modelspace()
    texts=[t.dxf for t in model.query("TEXT")]
    features={f["id"]:f for f in data["features"]}
    notes={}
    for d in spans:
        groups={features[fid].get("group") for fid in d["refs"]}
        if len(groups)!=1 or not all(groups):
            continue
        group=groups.pop()
        tag=f"H{group:02d}"
        # The title and span columns are at 11 and 72 mm on the first sheet.
        evidence=[]
        for item in texts:
            if item.text!=tag or item.layer!="AX_DIM" or item.insert.x<=0:
                continue
            factor=item.insert.x/11
            if not 0<item.insert.y/factor<90:
                continue
            for field in texts:
                if (field.layer=="AX_FRAME" and abs(field.insert.y-item.insert.y)<1e-6
                        and abs(field.insert.x/factor-72)<1e-6 and field.text==fmt(d["value"])):
                    evidence.append(field.text)
        if len(evidence)==1:
            notes[d["id"]]=(f'总图 {tag} 已印段长 {evidence[0]} mm，模型区间 '
                            f'{d["a"][2]} 至 {d["b"][2]} mm。印值相符，端点未获同精度证明，孔深待核。')
    return notes


def run(orig,prior,final,dest,recheck=None):
    dest.mkdir(parents=True,exist_ok=False)
    changes=[]
    manual=[]
    native=[]
    merges=[]
    missing=[]
    totals={}
    for key,name in (("gt","gt.step"),("gt-small","gt (1).step")):
        orders=[root/"cases"/key for root in (orig,prior,final)]
        tests=[read(p/"test.json") for p in orders]
        assert len(set(t["sha256"] for t in tests))==1
        assert len(set((t["axis"],tuple(t["size"])) for t in tests))==1
        previous=read(ROOT/"out/p0-compare/verified.json")[key]
        assert previous["sha256"]==tests[-1]["sha256"]
        assert previous["dwg"]==hashlib.sha256((orders[1]/"sheet.dwg").read_bytes()).hexdigest()
        records=[read(p/"engineering.json") for p in orders]
        if recheck:
            audit=read(recheck/"projection.json")[key]
            assert audit["sha256"]==tests[-1]["sha256"]
            current=read(recheck/"cases"/key/"engineering.json")
            assert current["quality"]["summary"]==audit["summary"]
            for field in ("native","overview",*BUCKETS):
                assert records[-1][field]==current[field]
            records[-1]=current
        starting,middle,e=records
        spans=rounded_spans(orders[-1],e)
        before,first,now=map(keyed,records)
        assert previous["inventory"]==middle["quality"]["inventory"]
        oldsets=[{r["id"]:r for r in j["native"]} for j in records]
        diff={k:[oldsets[1][k]["fid"],r["fid"]] for k,r in oldsets[2].items()
              if k in oldsets[1] and oldsets[1][k]["fid"]!=r["fid"]}
        for check in oldsets[:2]:
            for id0,row in check.items():
                assert oldsets[2][id0]["kind"]==row["kind"] and abs(oldsets[2][id0]["value"]-row["value"])<.0002
        for k,d in oldsets[-1].items():
            w=d["witness"]
            native.append([name,k,d["kind"],d["value"],*[old.get(k,{}).get("fid") for old in oldsets],
                           " / ".join(d["refs"]),json.dumps(w["byFeature"]),"参考" if d.get("reference") else "原生",
                           json.dumps(w["ends"]),json.dumps(w["axes"]),"/".join(w.get("projectedRims",[])),
                           json.dumps(w.get("sectionProof",{}))])
        mapped={}
        for k,(typ,d) in {**before,**first}.items():
            if k in now:
                mapped[k]=k
            else:
                # Exact, unique physical source only. Never pair unrelated equal values.
                matches=[n for n,(_,new) in now.items() if new.get("microPlane") and
                         all(new.get(field)==d.get(field) for field in ("fid","label","view","kind","axis","center"))
                         and abs(new["value"]-d["value"])<.001]
                assert len(matches)==1,(name,k,matches)
                mapped[k]=matches[0]
        reverse={new:old for old,new in mapped.items()}
        assert len(mapped)==len(reverse)
        phase=Counter()
        labels={d["id"]:d for d in e["features"]}
        for ident,(channel,d) in now.items():
            initial=reverse.get(ident)
            start,source=before.get(initial,(None,{}))
            stage,old=first.get(initial,(None,{}))
            row=[name,initial,ident,d["fid"],d["label"],d["kind"],source.get("value"),old.get("value"),d["value"],
                 BUCKETS.get(start,"未单列"),BUCKETS.get(stage,"未单列"),BUCKETS[channel],INTENT[role(d)],
                 d.get("page") or d.get("ledger",{}).get("page")," / ".join(d["refs"]),
                 ",".join(map(str,d["witness"]["faces"])),d["reason"],json.dumps(d.get("evidence",[]),ensure_ascii=False),
                 json.dumps(d.get("microPlane",{})),",".join(d.get("derivedFrom",[])),spans.get(ident)]
            changes.append(row)
            if start=="deferred":
                missing.append(row)
                phase[channel]+=1
        for m in e['quality']['merged']:
            merges.append([name,m["source"],m["target"],m["fid"],m["targetFid"],m["label"],m["value"],m["axis"],str(m["faces"])])
        for problem in e["quality"]["issues"]:
            feature=labels.get(problem["fid"],{})
            manual.append([name,problem["level"],problem["code"],problem["id"],problem["fid"],feature.get("type"),
                           problem["message"],problem.get("page"),str(problem.get("location")),str(feature.get("faces",[])),
                           spans.get(problem["id"])])
        assert sum(phase.values())==len(starting["deferred"])
        totals[key]=dict(previousPending=dict(phase),ownerChanges=diff,
                         additional=len(now)-len(first),changedIDs={a:b for a,b in mapped.items() if a!=b},
                         addedNative=sorted(oldsets[2].keys()-oldsets[1].keys()),nativeByVersion=list(map(len,oldsets)))
    header="样件 原编号 本轮编号 主特征 项目 类型 基线值 首轮值 本轮值 基线载体 首轮载体 本轮载体 工程判定 页号 关联特征 面号 理由 复用证据 微斜面证据 参考来源 印值待核"
    table(dest/"candidates.csv",header,changes)
    table(dest/"initial-pending.csv",header,missing)
    table(dest/"new-candidates.csv",header,[r for r in changes if r[10]=="未单列"])
    table(dest/"manual.csv","样件 级别 类别 尺寸 特征 结构 复核原因 页号 定位点 关联面 印值待核",manual)
    table(dest/"native.csv","样件 尺寸 类型 数值 基线主特征 首轮主特征 本轮主特征 成员 测量面 角色 端面 轴与共边 投影 截面",native)
    table(dest/"merges.csv","样件 原始编号 保留编号 来源特征 主特征 项目 数值 方向 面号",merges)
    (dest/"delta.json").write_text(json.dumps(totals,indent=2,ensure_ascii=False),encoding="utf8")
    print(totals)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for a in ("orig","prior","final","dest"):
        p.add_argument(a,type=Path)
    p.add_argument("--recheck",type=Path)
    assert __debug__
    run(**vars(p.parse_args()))
