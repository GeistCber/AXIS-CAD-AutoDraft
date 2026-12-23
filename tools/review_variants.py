"""Blind geometry checks with independent nominal dimensions. Never used by the product."""
from pathlib import Path
from math import cos,sin,pi
from types import SimpleNamespace
import sys,json,hashlib,gc
from tools.standards import box,rod,cut
from tools import regress
from OCP.gp import gp_Pnt,gp_Ax2,gp_Dir,gp_Ax1,gp_Trsf
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.BRepPrimAPI import BRepPrimAPI_MakeSphere
from OCP.STEPControl import STEPControl_Writer, STEPControl_AsIs
from OCP.IFSelect import IFSelect_RetDone
from OCP.Interface import Interface_Static
from OCP.BRepCheck import BRepCheck_Analyzer

def alter(shape,tr):
    return BRepBuilderAPI_Transform(shape,tr,True).Shape()

def batch():
    plate=cut(cut(box(80,60,20),rod(4,22,23,19,-1)),rod(8,7,23,19,14))
    def ctr(x,y,s=1):
        return [('孔位 X',x*s),('孔位 Y',y*s),('沉孔深',6*s),('孔径',16*s),('孔径',8*s)]
    yield 'hand',plate,'Z',ctr(23,19)
    tr=gp_Trsf()
    tr.SetMirror(gp_Ax2(gp_Pnt(40,0,0),gp_Dir(1,0,0)))
    yield 'mirror',alter(plate,tr),'Z',ctr(57,19)
    tr.SetScale(gp_Pnt(1,2,3),1.25)
    yield 'scaled',alter(plate,tr),'Z',ctr(23,19,1.25)
    tr.SetRotation(gp_Ax1(gp_Pnt(),gp_Dir(0,0,1)),pi/2)
    yield 'turned',alter(plate,tr),'Z',ctr(41,23)
    yield 'inch',plate,'Z',ctr(23,19)
    # Opposite openings, both Ø12. The solid web between the two bottoms is 9 mm.
    split=cut(cut(box(75,55,23),rod(6,6,13,17,-1)),rod(6,10,13,17,14))
    yield 'opposite',split,'Z',[('孔深',5),('孔深',9)]
    crossed=cut(cut(box(72,54,12),box(42,6,14,15,24,-1)),box(8,30,14,32,12,-1))
    yield 'crossed',crossed,'Z',[('槽长',42),('槽宽',6),('槽长',30),('槽宽',8)]
    ring=cut(rod(60,20),rod(52,22,z=-1))
    for i in range(9):
        angle=2*pi*i/9
        ring=cut(ring,BRepPrimAPI_MakeSphere(gp_Pnt(56*cos(angle),56*sin(angle),10),7).Shape())
    nominal=[('外形',120),('外形',120),('外形',20),('球窝直径',14),('球心分布圆',112)]
    for axis in 'XYZ':yield 'ring-'+axis,ring,axis,nominal
    tr.SetRotation(gp_Ax1(gp_Pnt(),gp_Dir(1,0,0)),pi/2)
    yield 'transposed',alter(ring,tr),'Y',nominal

def run(tag):
    out=Path("out")/tag
    out.mkdir(exist_ok=False)
    args=SimpleNamespace(base=out,version='eng-'+tag,fresh=True,mode='standard')
    samples={}
    for n,shape,axis,truth in batch():
        assert BRepCheck_Analyzer(shape).IsValid()
        path=out/(n+'.step')
        writer=STEPControl_Writer()
        assert Interface_Static.SetCVal_s('write.step.unit','INCH' if n=='inch' else 'MM')
        assert writer.Transfer(shape,STEPControl_AsIs)==IFSelect_RetDone
        assert writer.Write(str(path))==IFSelect_RetDone
        if n=='inch':assert b'CONVERSION_BASED_UNIT' in path.read_bytes() and b'INCH' in path.read_bytes().upper()
        samples[n]=dict(axis=axis,truth=truth,sha=hashlib.sha256(path.read_bytes()).hexdigest())
    (out/'truth.json').write_text(json.dumps(samples,ensure_ascii=False,indent=2),encoding='utf8')
    results=[]
    def assess(n,e,truth):
        dims=e['dimensions']+e['overview']
        ids=[]
        for label,value in truth:
            d=next((d for d in dims if label in d['label'] and abs(d['value']-value)<.01 and
                    d['witness']['faces'] and not d['witness']['issues']),None)
            ids.append(d['id'] if d else None)
            if d:dims.remove(d)
        return ids
    for n,q in samples.items():
        t=regress.evaluate((n,out/(n+'.step'),q['axis'],q['sha']),args)
        case=out/'cases'/n
        result=dict(name=n,state=t['state'],message=t.get('message',''))
        if t['state']=='exported':
            e=json.loads((case/'engineering.json').read_bytes())
            dec=json.loads((case/'decision.json').read_bytes())
            result.update(status=dec['status'],ids=assess(n,e,q['truth']),labels=[[d['label'],d['value']]for d in e['dimensions']],
                blocks=[v['code']for v in dec['blocks']],size=t['size'])
        results.append(result)
        if n=='hand' and t['state']=='exported':
            data=json.loads((regress.CACHE/args.version/(regress.DIGEST+q['sha'][:16]+q['axis'])/'part.json').read_bytes())
            s=regress.Sheet(data,'origin','DATUM',options=dict(mode='standard',datum='custom',origin=[-30,-20,-10]))
            f=out/'cases'/'origin'
            regress.export(s,f)
            shifted=json.loads((f/'engineering.json').read_bytes())
            nominal=[('孔位 X',13),('孔位 Y',9),('沉孔深',6)]
            results.append(dict(name='origin',truth=nominal,ids=assess(n,shifted,nominal),datum=shifted['datum']['origin']))
        gc.collect()
    (out/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
    for x in results:print(x['name'],x.get('status',x.get('state')),x.get('ids'),str(x.get('message',''))[-120:])
if __name__=='__main__':run(sys.argv[1])
