"""External drawing requirements. Values fixed before implementation, not loaded by the engine."""
import json,sys
from pathlib import Path
# Only subsets with a known reference are graded. Each measurement needs a matching B-Rep owner.
TARGETS={
 "CD-ball-cage":[("外形",120),("球窝直径",14),("球心分布圆",112)],
 "QD-golden_oriented_slots":[("通槽长",24),("通槽宽",6),("槽方向",30),("槽节距",30)],
 "QD-golden_double_d_bore":[("对边",7.2),("母圆直径",10)],
 "QD-golden_round_bottom_blind_slot":[("底槽长",20),("底槽宽",10),("底槽深",3),("槽底半径",3)],
 "CD-angle-block":[("斜面角",30),("斜孔直径",10),("斜孔深",15)],
 "CD-stepped-shaft":[("轴槽长",40),("轴槽宽",8),("轴槽深",4),("轴段长",1.3),("轴段直径",23.9)],
 "CD-cover-plate":[("通窗长",60),("通窗宽",30),("内圆角",6)],
 "CD-laser-cut-plate":[("长圆槽长",28),("长圆槽宽",8)],
 "CD-milled-l-bracket":[("长圆槽长",25),("长圆槽宽",9),("长圆槽长",41),("长圆槽宽",11)],
 "CTC05-A":[("端部半径",19.05)],"QD-edge_open_pocket_floor_hole":[("端部半径",5)],
 "gt":[("锥轴末端",204),("锥孔末端",35.9),("锥孔末端",35.4909),("锥孔始端",245),("锥孔末端",200),("锥面夹角",90),("锥面夹角",90)]
}
def check(name,e):
    dims=e['dimensions']+e['overview']
    result=[]
    for label,val in TARGETS.get(name,[])+([("外形",120),("外形",20)] if name=="CD-ball-cage" else []):
        def valid(d):
            if label not in d['label'] or abs(d['value']-val)>(.05 if d['kind']=='angle' else .01):return False
            w=d.get('witness',{})
            if w.get('issues') or not w.get('faces'):return False
            if name=='gt' and val==90:
                if not any(x['id']==d['fid'] and abs(x['params']['length']-.5)<.001 for x in e['features']):return False
            if label=='端部半径':
                if name=='CTC05-A':return abs(d['a'][0]-203.2)<.01
                return abs(d['a'][0]-6)<.01 and abs(d['a'][1]-10)<.01
            return True
        match=next((d for d in dims if valid(d)),None)
        result.append([label,val,match['id'] if match else None])
        if match:dims.remove(match)
    return result
if __name__=='__main__':
    base=Path(sys.argv[1])
    for name in TARGETS:
        p=next(base.glob('**/cases/'+name+'/engineering.json'),None)
        if p:
            rows=check(name,json.loads(p.read_bytes()))
            print(name,[r[:2] for r in rows if not r[2]])
