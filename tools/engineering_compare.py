"""Local comparison of actual web exports, desk logs and archived PDFs. No server."""
from pathlib import Path
from collections import Counter
import hashlib,json,sys,shutil,math
import fitz

def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(v):return json.dumps(v,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')

def audit_native(path):
    return {parts[0]:dict(fid=parts[1],cls=parts[3],value=float(parts[4]),handle=parts[6],proof=parts[-1])
        for row in path.read_text('utf-8-sig').splitlines() if row for parts in [row.split('\t')]}

def verify_desktop(web,desk,movie):
    checks={}
    for path in sorted(web.glob('*/web.json')):
        name=path.parent.name
        origin=movie if name=='REF-counter' else path.parent
        part=desk/'out'/name
        md=read(origin/'engineering.json')
        decision=read(origin/'decision.json')
        assert sha(part/'sheet.dxf')==sha(origin/'sheet.dxf')==decision['sha256']
        assert decision['model']==read(path)['sha256']
        assert decision['status']=='review' and not decision['blocks']
        measures={}
        for phase in ('import','reopen'):
            cad=audit_native(part/(phase+'-native.tsv'))
            assert len(cad)==len(md['native'])
            for d in md['native']:
                row=cad[d['id']]
                support=json.loads(row["proof"].split("|")[-1])
                assert d['fid']==row['fid'] and abs(d['value']-row['value'])<.0002
                assert d['witness']['faces']==support['faces'] and not support["issues"]
                if phase=='reopen':
                    assert row['cls']==measures[d["id"]]["cls"] and row['proof']==measures[d["id"]]["proof"]
            measures=cad
        opened=[row.split('\t')[-1] for row in (desk/'live.tsv').read_text('utf-8-sig').splitlines()
                if row.startswith(name+'\treopen\t')]
        assert len(opened)==1 and Path(opened[0]).parent.resolve()==part.resolve()
        actual=part/Path(opened[0]).name
        checks[name]=dict(model=decision["model"],dxf=decision['sha256'],dwg=sha(actual),file=actual.name,dims=len(cad),
            maxError=max(abs(d["value"]-cad[d['id']]["value"])for d in md['native']),
            classes=dict(Counter(d['cls'] for d in cad.values())),handles={k:v['handle']for k,v in cad.items()})
    return checks

def measure_set(e):
    out={}
    for field,label in [('overview','总图'),('dimensions','图面'),('tabulated','表列'),('covered','已有表达'),('deferred','待排或待核'),('hidden','隐藏')]:
        for d in e[field]:
            assert d["id"] not in out
            q=d.get("ledger",d)
            loc=q.get('location') or (d.get('evidence') or [{}])[0].get('location')
            page=q.get('page') or (d.get('evidence') or [{}])[0].get('page')
            out[d['id']]=dict(fid=d['fid'],label=d['label'],value=d['value'],channel=label,
                kind=d['kind'],ref=d.get('reference',False),need=d.get('need'),reason=d.get('reason',''),
                view=d.get('view'),faces=d['witness'].get('faces'),point=loc,page=page,example=d.get('example'))
    return out

def primary_projection(p0,now,before,after):
    """Map measured midpoints to the old plan, only for a verified common frame.
    X and Y centres of old native overall dimensions determine drawing scale.
    No synthetic dimension, source face or manufacturing claim is added.
    """
    if read(p0/'test.json')['axis']!=read(now/'web.json')['axis']:return {}
    if before['paper']!='A3' or after['paper']!='A3':return {}
    if before['features'][0]['params']!=after['features'][0]['params']:return {}
    p={d['outlineAxis']:d for d in before['overview'] if d.get('outlineAxis')in(0,1)}
    if len(p)!=2 or not (p0/'import-native.tsv').exists():return {}
    center=[p[i]['location'][i]for i in range(2)]
    raw={row[0]:list(map(float,row[5].split(',')))for row in (line.split('\t')for line in
        (p0/'import-native.tsv').read_text('utf-8-sig').splitlines()) if row[0] in (p[0]['id'],p[1]['id'])}
    if len(raw)!=2:return {}
    scales=[]
    for j in range(2):
        a,b=raw[p[j]['id']][j::2]
        if abs(abs(b-a)-p[j]['value'])>.0002 or a+b<=0:return {}
        scales.append(2*(297-center[j] if j else center[j])/(a+b))
    if abs(scales[0]-scales[1])>1e-6:return {}
    points={}
    for d in after['dimensions']+after['tabulated']:
        if not d.get('a') or not d.get('b'):continue
        if d.get('kind')=='angle':continue
        points[d['id']]=[center[i]+(-1 if i else 1)*scales[i]*(d['a'][i]+d['b'][i])/2 for i in (0,1)]
    return points

def make(audit,folder,submission,desktop,take):
    out=Path("out")/folder
    out.mkdir(exist_ok=True)
    web=Path('out')/submission/'cases'
    desk=Path("out")/desktop
    checks=verify_desktop(web,desk,Path('out')/take)
    (out/'desktop.json').write_text(dump(checks),encoding='utf8')
    print("DWG",len(checks),sum(v["dims"] for v in checks.values()),max(x['maxError']for x in checks.values()))
    from tools.engineering_truth import check
    data={}
    for n in ['gt','gt-small']:
        p0=audit/'out/public-step-v3.hist/cases'/n
        now=web/n
        assert read(p0/'test.json')['sha256']==checks[n]['model']
        before,after=[read(p/'engineering.json')for p in [p0,now]]
        truth=check(n,after)
        assert all(t[2] for t in truth)
        hot={t[2] for t in truth}
        old,new=map(measure_set,(before,after))
        pages=[]
        for ix,p in enumerate([p0,now]):
            sub=out/(n+str(ix))
            sub.mkdir(exist_ok=True)
            changed=not (sub/'sheet.pdf').exists() or sha(p/'sheet.pdf')!=sha(sub/'sheet.pdf')
            if changed:
                shutil.copyfile(p/'sheet.pdf',sub/'sheet.pdf')
            with fitz.open(p/'sheet.pdf') as pdf:
                pages.append(len(pdf))
                for i,page in enumerate(pdf,1):
                    dest=sub/(str(i)+'.png')
                    if changed or not dest.exists():page.get_pixmap(matrix=fitz.Matrix(2.4,2.4)).save(dest)
        records=[]
        projected=primary_projection(p0,now,before,after)
        for uid in dict.fromkeys([*new,*old]):
            b=old.get(uid)
            c=new.get(uid)
            if not c:change='未匹配'
            elif not b:change='新增'+c['channel']
            elif b['faces']!=c['faces'] or abs(b["value"]-c["value"])>.0002:change='支撑变化'
            elif b['fid']!=c['fid']:change='特征编号变化'
            elif b['channel']!=c['channel']:change=b["channel"]+'转'+c['channel']
            elif b["ref"]!=c["ref"]:change='参考变化'
            else:change='保留'
            records.append(dict(uid=uid,b=b,c=c,change=change,hot=uid in hot,projected=None if b else projected.get(uid),handle=checks[n]['handles'].get(uid)))
        def order(r):
            d=r['c'] or r['b']
            return (not r['hot'],r['change']=='保留',not bool(r['handle']),
                    0 if d['kind']=='diameter' or '直径' in d['label'] else 1,d['page'] or 100,d['fid'],r['uid'])
        records.sort(key=order)
        print(n,Counter(d["change"] for d in records))
        data[n]=dict(title=read(now/'web.json')['source'],pages=pages,counts=[len(before['native']),len(after['native'])],
                records=records,review=after['quality']['summary']['review'],hash=checks[n]['model'])
    (out/"records.json").write_text(dump(data),encoding="utf8")
    template=Path(__file__).with_name("review_compare.html").read_text(encoding='utf8')
    (out/'index.html').write_text(template.replace('__MODELS__',dump(data)).replace('__DESKTOP__',desktop).replace('__WEB__',submission),encoding='utf8')
if __name__=="__main__":make(Path(sys.argv[1]),*sys.argv[2:])
