"""Verify GT links against actual printed words, desktop receipts and STEP batch manifests."""
import csv, re, json, hashlib, subprocess, sys
from collections import Counter
from pathlib import Path

BASE=Path(__file__).resolve().parents[1]
OUT=BASE/'out'
AUDIT=OUT/'acceptance'
WEB=OUT/'review-end'/'cases'
DESK=OUT/'desktop-r5'/'out'
GT=('gt','gt-small')

def read(path):
    return json.loads(path.read_bytes())

def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def dxf():
    import ezdxf
    from tools.drawing_audit import native
    for n in GT:
        f=WEB/n
        doc=ezdxf.readfile(f/'sheet.dxf')
        _,report=native(f,doc)
        assert not report['errors'] and not report['absent']
        assert doc.units==4
        detail={}
        for ent in doc.modelspace().query('DIMENSION'):
            uid, fid=[v.value for v in ent.get_xdata('AXIS')[:2]]
            assert uid not in detail
            detail[uid]=dict(feature=fid,layer=ent.dxf.layer,handle=ent.dxf.handle,type=ent.dimtype)
        assert len(detail)==report['n']
        (AUDIT/(n+'-web-dxf.json')).write_text(json.dumps(detail),encoding='utf8')

def inspect():
    import fitz
    from tools.engineering_compare import audit_native,measure_set
    from tools.engineering_truth import check
    python=BASE/'.venv/Scripts/python.exe'
    subprocess.run([str(python),'-m','tools.verify_coverage','--native'],cwd=BASE,check=True)
    results=[]
    desktop=read(AUDIT/'desktop.json')
    records=read(AUDIT/'records.json')
    for n in GT:
        source=WEB/n
        e=read(source/'engineering.json')
        summary=measure_set(e)
        before=records[n]
        desk=DESK/n
        host=desktop[n]
        assert sha(desk/host['file'])==host['dwg']
        assert sha(source/'sheet.dxf')==host['dxf']==sha(desk/'sheet.dxf')
        assert before['hash']==host['model']==read(source/'web.json')['sha256']
        native={d['id']:d for d in e['native']}
        dx=read(AUDIT/(n+'-web-dxf.json'))
        cad=[audit_native(desk/(s+'-native.tsv'))for s in ('import','reopen')]
        assert set(native)==set(dx)==set(cad[0])==set(cad[1])=={d['uid']for d in before['records'] if d['handle']}
        truth=check(n,e)
        assert all(t[2] for t in truth)
        assert {t[2] for t in truth}=={r['uid']for r in before['records']if r['hot']}
        assert len(summary)==len(before['records'])
        used=set()
        with fitz.open(source/'sheet.pdf') as pdf:
            words=[p.get_text('words') for p in pdf]
            for r in before['records']:
                d=r['c'];uid=r['uid']
                assert d==summary[uid]
                row=dict(part=n,uid=uid,fid=d['fid'],label=d['label'],page=d['page'],value=d['value'],
                         mark=d['channel'],reason=d['reason'],hot=r['hot'],ref=d['ref'],printed='',dwg='',dxf='',faces=d['faces'])
                results.append(row)
                if uid not in native:continue
                assert dx[uid]['feature']==d['fid'] and dx[uid]['layer']=='AX_DIM'
                assert native[uid]['witness']['faces']==d['faces'] and d['faces']
                for m in cad:
                    item=m[uid]
                    assert item['fid']==d['fid'] and abs(item['value']-d['value'])<.0002
                    proof=json.loads(item['proof'].split('|')[-1])
                    assert proof['faces']==d['faces'] and not proof['issues']
                assert cad[0][uid]['cls']==cad[1][uid]['cls']
                assert r['handle']==cad[1][uid]['handle']
                # One word must contain the stored anchor. A neighbouring equal value is insufficient.
                pt=fitz.Point(*[v*72/25.4 for v in d['point']])
                hits=[(i,w[4])for i,w in enumerate(words[d['page']-1]) if fitz.Rect(w[:4]).contains(pt)]
                assert len(hits)==1,(n,uid,hits)
                i,word=hits[0]
                key=(d['page'],i)
                assert key not in used,(uid,word)
                used.add(key)
                # Read the value after the repetition count, not the count itself.
                printed=re.findall(r'\d+(?:\.\d+)?',word.split('×')[-1])
                assert len(printed)==1 and abs(float(printed[0])-d['value'])<=.000501,(uid,word,d['value'])
                assert ('°'in word)==(d['kind']=='angle')
                row.update(printed=word,dwg=r['handle'],dxf=dx[uid]['handle'])
        assert len(used)==len(native)
    batch=OUT/'public-step-v3.final'
    manifest=read(batch/'manifest.json')
    samples=[json.loads(line) for line in (batch/'evidence.jsonl').read_text(encoding='utf8').splitlines()]
    assert len(manifest)==len(samples)==len(set(x['id']for x in samples))==400
    assert {(n,ax,h)for n,f,ax,h in manifest}=={(x['id'],x['request'],x['sha256'])for x in samples}
    cases=read(AUDIT/'cases.json')
    assert {(t['id'],t.get('decision',t['state']))for t in samples}=={(t['name'],t['state'])for t in cases}
    counts=Counter(r['mark']for r in results)
    report=dict(channels=dict(counts),tracked=sum(bool(r['dwg'])for r in results),
                priority=sum(bool(r['hot'])for r in results),rows=results,
                pending=dict(Counter(r['reason']for r in results if r['mark']=='待排或待核')),
                main=dict(Counter(r['state']for r in cases if r['main'])),
                additional=dict(Counter(r['state']for r in cases if not r['main'])),
                reviewMissing=sum(1 for r in cases if r['main'] and r['state']=='review' and r['counts'].get('missing')),
                detail=read(AUDIT/'summary.json')['main'])
    print({k:v for k,v in report.items() if k not in ('rows','detail')})
    with (AUDIT/'print-check.csv').open('w',newline='',encoding='utf-8-sig')as f:
        w=csv.writer(f)
        w.writerow('原件 特征 尺寸ID 名称 处置 参考 页码 数值 PDF实印 DXF句柄 DWG句柄 支撑面 说明'.split())
        for r in results:
            w.writerow([r[k]for k in ('part','fid','uid','label','mark','ref','page','value','printed','dxf','dwg','faces','reason')])
    data=json.dumps(report,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    (AUDIT/'print-check.json').write_text(data,encoding='utf8')
    tpl=Path(__file__).with_name('verify_coverage.html')
    if tpl.exists():
        (AUDIT/'coverage.html').write_text(tpl.read_text(encoding='utf8').replace('__CHECK__',data),encoding='utf8')

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Validation needs assertions enabled')
    if sys.argv[1:]==['--native']:dxf()
    else:inspect()
