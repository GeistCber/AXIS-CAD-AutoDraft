"""Build an offline inspection report from actual outputs, including rejected jobs."""
from pathlib import Path
from collections import Counter
from statistics import median
from tools.engineering_truth import check
import sys,hashlib,json,math,csv,shutil

def load(p):return json.loads(p.read_bytes())
def sha(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def encode(v):return json.dumps(v,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
def readruns(f):
    return {x['id']:x for x in map(json.loads,(f/'evidence.jsonl').read_text(encoding='utf8').splitlines())}

def run(audit,dest,shots):
    out=Path('out')/dest
    base=Path('out/public-step-v3.final')
    inputs=load(base/'manifest.json')
    builds=load(base/'build.json')
    assert sha(Path('bin/Release/Axis.AutoCAD.dll'))==builds['dll']
    assert all(sha(Path('engine')/fn)==v for fn,v in builds['engine'].items())
    versions={n:readruns(Path('out/public-step-v3.'+n)) for n in ('full','repeat2','repeat3','final')}
    for name in ('verify2','verify3'):
        folder=Path('out/public-step-v3.'+name)
        if (folder/'evidence.jsonl').exists():
            data=readruns(folder)
            if len(data)==29:
                assert load(folder/'build.json')['engine']==builds['engine']
                assert load(folder/'build.json')['dll']==builds['dll']
                versions[name]=data
    rows=versions['final']
    assert len(inputs)==len(rows)==400 and len(versions['repeat3'])==29
    main={k for k in rows if not k.startswith('repeat-')}
    assert len(main)==377
    assert all(rows[n]['sha256']==h and rows[n]['request']==axis for n,p,axis,h in inputs)
    old={('repeat-' if s=='rerun' else '')+f.parent.name:f.parent for s in ('hist','web','rerun')
         for f in (audit/('out/public-step-v3.'+s)).glob('cases/*/test.json')}
    assert old.keys()==rows.keys()
    paper=load(base/'paper-check.json')
    cases=[]
    issue_rows=[]
    saved=load(out/'desktop.json')
    guards=load(Path('out/guard2/results.json'))
    assert len(guards)==19 and all(x['passed']for x in guards)
    snaps=[t for t in load(Path("out")/shots/"trace.json") if 'ok'in t]
    assert len(snaps)==10 and all(t['ok']for t in snaps)
    (out/'screen').mkdir(exist_ok=True)
    for t in snaps:
        for prefix,source in [('old',audit/'screen2'),('new',Path("out")/shots)]:
            fn=t['file']+'.png'
            shutil.copyfile(source/fn,out/'screen'/(prefix+'-'+fn))
    focus={q[0]:q for q in load(audit/'重点案例.json')}
    for n,x in rows.items():
        prev=old[n]; b=load(prev/'test.json')
        folder=base/'cases'/n
        assert x['sha256']==b['sha256'],n
        name=n.removeprefix('repeat-')
        ref=focus.get(name)
        first=n in main
        p0=check(name,load(prev/'engineering.json')) if (prev/'engineering.json').exists() else []
        state=x.get("decision",x['state'])
        rec=dict(name=n,main=first,sha=x['sha256'],kind=x['type'],axis=x.get("axis","—"),request=x['request'],
                 state=state,pages=x.get('pages',0),dims=x.get('dimensions',0),sec=x['seconds'],
                 before=[b.get("pages",0),b.get("dimensions",0),b.get('axis','—')],oldtruth=p0,
                 label=ref[3] if ref else '',note=ref[6] if ref else '',grade=ref[1] if ref else '',
                 old=(prev/'sheet.pdf').resolve().as_uri() if (prev/'sheet.pdf').exists() else None,
                 truth=x.get('semantic',[]),checks=x.get('checks',[]),trials=[],problems=[],counts={},codes={},
                 err=x.get('message','').strip().split('\n')[-1][-190:],fallback=x.get('projectionFallback',False))
        cases.append(rec)
        if n in versions['repeat3']:
            for v,arr in versions.items():
                q=arr[n]
                assert q['sha256']==x['sha256']
                rec["trials"].append([v,q['state'],q.get("decision"),q.get("dimensions"),q.get("pages"),q['seconds'],q.get("values")==x.get("values")])
        if x['state']!='exported':continue
        e=load(folder/'engineering.json')
        decision=load(folder/'decision.json')
        dxf=load(folder/'dxf-audit.json')
        pdf=paper[n]
        native=e['native']
        assert len(native)==dxf['n']==rec['dims'] and pdf['pages']==rec['pages']
        assert decision['model']==rec['sha'] and not decision['manufacturingCoverage']
        assert (folder/'sheet.ok').exists()==(state=='review')
        if state=='review':assert sha(folder/'sheet.dxf')==decision['sha256']
        assert decision['status']==state
        issues=e['quality']['issues']
        counts=Counter(t['level']for t in issues)
        rec.update(counts=dict(counts),codes=dict(Counter(t['code']for t in issues if t['level']=='missing')),
            problems=[[t['level'],t.get('fid'),t.get('page'),t.get('message'),t.get('id'),t.get('code')]for t in issues],
            blocks=list(dict.fromkeys(t.get('code','?')for t in decision['blocks'])),errors=len(dxf['errors'])+len(dxf['absent']),
            angles=len(dxf['angles']),assoc=dxf['assoc'],spans=pdf['spans'],out=len(pdf['outside']),pairs=len(pdf['pairs']),
            rotated=sum(abs(x[2])>.01 for x in pdf['angles']),printedAngles=len(pdf['angles']),
            witnesses=sum(not d['witness']['faces'] or bool(d['witness']['issues']) for d in native),
            leaders=x['quality'].get('leaders',0),conflicts=x['quality']['conflicts'],
            duplicate=x['quality'].get('duplicate',0),warnings=decision.get('layoutWarnings'),
            classes=x['nativeKinds'],candidate=x['quality'].get('candidateTotal'),hidden=x['quality'].get('hidden'),
            refs=x['quality'].get('referenceNative'),tab=x['quality'].get('tabulated'))
        issue_rows.extend([[n,*q]for q in rec['problems']])
        host=name.replace('_','-')
        if first and host in saved:
            assert rec['sha']==saved[host]['model'] and rec['dims']==saved[host]['dims']
            rec['desk']=host
            rec['dwg']=saved[host]['file']
        if (folder/'reopened.json').exists():
            r=load(folder/'reopened.json')
            assert r['dwg_sha256']==sha(folder/'sheet.dwg')
            assert r['dimensions']==len(native) and 'errors=0' in r['linkReport']
            assert load(folder/'core.json')['state']=='passed'
            rec['core']=[r['dimensions'],r['max_error'],r['crossings']]
    def stats(data):
        reported=[x for x in data if x['dims']]
        secs=sorted(float(x['sec']) for x in data)
        totals={key:sum(x[key] or 0 for x in reported) for key in ('pages','dims','errors','witnesses','angles','assoc','spans','out','pairs','printedAngles','rotated','leaders','conflicts','duplicate','warnings','hidden')}
        counts=Counter();codes=Counter();blocks=Counter()
        for x in reported:
            counts.update(x['counts']);codes.update(x['codes']);blocks.update(x['blocks'])
        checks=[c for x in data for c in x['checks']]
        truth=[t for x in data for t in x['truth']]
        oldtruth=[t for x in data for t in x['oldtruth']]
        core=[x['core'] for x in reported if x.get('core')]
        return dict(n=len(data),unique=len(set(x['sha']for x in data)),states=dict(Counter(x['state']for x in data)),
             prev=[sum(bool(x['before'][1])for x in data),sum(x['before'][0]for x in data),sum(x['before'][1]for x in data)],
             times=[median(secs),secs[math.ceil(len(data)*.95)-1],secs[-1]],
             checks=dict(Counter((str(len(x['target']))+'-'+x['status'])for x in checks)),
             semantic=[sum(bool(t[2])for t in oldtruth),len(oldtruth),sum(bool(t[2])for t in truth),len(truth)],
             missingJobs=sum(bool(x['counts'].get('missing'))for x in reported),
             reviewMissing=sum(x['state']=='review' and bool(x['counts'].get('missing'))for x in reported),
             blocks=dict(blocks),issues=dict(counts),codes=dict(codes),fallback=sum(bool(x['fallback'])for x in reported),
             core=[len(core),sum(x[0]for x in core),max((x[1]for x in core),default=0),sum(x[2]for x in core)],**totals)
    summary={k:stats([r for r in cases if r['main']==v]) for k,v in [('main',True),('extra',False)]}
    summary['desktop']=[len(saved),sum(x['dims']for x in saved.values()),max(x['maxError']for x in saved.values())]
    summary['tests']={k:[len(a),dict(Counter(x['state']for x in a.values()))]for k,a in versions.items()}
    summary['baseline']=builds['commit'];summary['dll']=builds['dll']
    print(encode(summary))
    assert len(paper)==348 and len([x for x in cases if x.get("desk")])==9
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
    (out/'cases.json').write_text(encode(cases),encoding='utf8')
    with (out/'cases.csv').open('w',encoding='utf-8-sig',newline='')as f:
        w=csv.writer(f);w.writerow('样件 组别 状态 旧页数 旧原生 新页数 新原生 请求视向 实际视向 耗时秒 阻断码 未表达 系统复核 语义旧匹配 语义新匹配 独立语义项 整件加工覆盖率 排版冲突 PDF越界 PDF重叠 DXF错误 Core重开 桌面实测 来源SHA256 原因'.split())
        for r in cases:
            w.writerow([r['name'],'主集' if r['main']else '补测',r['state'],*r['before'][:2],r['pages'],r['dims'],r['request'],r['axis'],r['sec'],
                        ','.join(r.get('blocks',[])),r['counts'].get('missing',0) if r['dims']else None,r['counts'].get('review',0) if r['dims']else None,
                        sum(bool(t[2])for t in r['oldtruth']) if r['oldtruth']else None,sum(bool(t[2])for t in r['truth']) if r['truth']else None,
                        len(r['truth']),'未评定',r.get('conflicts'),r.get('out'),r.get('pairs'),r.get('errors'),bool(r.get('core')),bool(r.get('desk')),r['sha'],r['err']])
    with (out/'issues.csv').open('w',encoding='utf-8-sig',newline='')as f:
        w=csv.writer(f);w.writerow('样件 级别 特征 页码 内容 尺寸 检查码'.split());w.writerows(issue_rows)
    tpl=Path(__file__).with_name('acceptance.html')
    if tpl.exists():(out/'regression.html').write_text(tpl.read_text(encoding='utf8').replace('__REPORT__',encode(dict(cases=cases,summary=summary,shots=snaps))),encoding='utf8')
if __name__=='__main__':run(Path(sys.argv[1]),*sys.argv[2:])
