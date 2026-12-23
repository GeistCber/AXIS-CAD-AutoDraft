"""Build one allowlisted demo ZIP. Check a fresh extraction, every frame and all STEP files."""
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile,ZIP_DEFLATED,ZIP_STORED
from datetime import datetime
import json,re,sys,subprocess,hashlib,gc

def load(p):return json.loads(p.read_bytes())
def sha(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()

def inspect(p):
    data=p.read_bytes()
    assert data
    if p.suffix=='.mp4':return
    assert not re.search(rb'(?i)(?:[a-z]:[\\/]|wxid_|xwechat|users[\\/]|@|access_token|api_key|github_pat_|ghp_)',data),p.name
    if p.suffix=='.step':
        assert data.startswith(b'ISO-10303-21;') and b'END-ISO-10303-21;' in data and b"('Author')" in data[:400]
        assert b"MANIFOLD_SOLID_BREP" in data
    else:
        s=data.decode('utf-8-sig')
        assert '\ufffd'not in s and '\0'not in s
        if '模型说明' in p.name:assert '本地开发演示' in s and '待核实' in s

def deliver(film,directory):
    assert __debug__
    assets=Path('docs/本地演示模板')
    report=Path('out/acceptance')
    out=Path('out')/directory
    movie=Path('out')/film
    base=Path('out/public-step-v3.final')
    files={p:assets/p for p in ['最终Prompt.txt','所用模型说明.txt','作品优势介绍.txt','素材包/素材说明.txt']}
    files['作品演示.mp4']=movie/'作品演示.mp4'
    dims={'AX-160':(160,160,52),'REF-flange':(150,150,16),'REF-counter':(80,60,20)}
    originals={}
    for n,filename,axis,h in load(base/'manifest.json'):
        if n not in dims:continue
        f=Path(filename)
        assert sha(f)==h
        if n=='AX-160':assert sha(Path('samples')/f.name)==h
        entry='素材包/'+f.name
        files[entry]=f
        originals[n]=(entry,h)
    assert len(originals)==3 and len(files)==8
    expected={name:sha(f) for name,f in files.items()}
    for f in files.values():inspect(f)
    edit=load(movie/'edit.json')
    assert edit['movie']==expected['作品演示.mp4'] and len(edit['narration'])==len(edit['clips'])==21
    assert '普通话' in files['最终Prompt.txt'].read_text(encoding='utf8')
    assert 'Kokoro' in files['所用模型说明.txt'].read_text(encoding='utf8')
    assert edit['dxf']==load(report/'desktop.json')['REF-counter']['dxf']
    out.mkdir(exist_ok=True)
    z=out/'AXIS轴线.zip'
    if not z.exists():
        with ZipFile(z,'x') as b:
            for name,p in files.items():
                b.write(p,name,compress_type=ZIP_STORED if name.endswith('.mp4') else ZIP_DEFLATED)
    extracted=out/'AXIS轴线'
    with ZipFile(z)as b:
        assert b.namelist()==list(files) and b.testzip() is None
        assert all(hashlib.sha256(b.read(k)).hexdigest()==v for k,v in expected.items())
        if not extracted.exists():b.extractall(extracted)
    assert {p.relative_to(extracted).as_posix():sha(p)for p in extracted.rglob('*') if p.is_file()}==expected
    video=extracted/'作品演示.mp4'
    info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries',
            'stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate,nb_frames,duration,sample_rate,channels:format=duration:format_tags','-of','json',str(video)]))
    clip,audio=info['streams']
    assert audio['codec_name']=='aac' and audio['sample_rate']=='48000'
    from tools.review_audio import inspect_audio
    sound=inspect_audio(video,edit,Path('out/film3/作品演示.mp4'))
    print('Audio',len(sound['lines']),sound['inputLUFS'],'LUFS',sound['peakDBTP'],'dBTP, gap',sound['maxPause'],flush=True)
    assert (clip['codec_name'],clip['width'],clip['height'],clip['pix_fmt'],clip['r_frame_rate'])==('h264',1920,1080,'yuv420p','24/1')
    assert 60<=float(info['format']['duration'])<=90 and int(clip['nb_frames'])==edit['frames']==sum(c['frames']for c in edit['clips'])
    assert not re.search(r'(?i)([a-z]:[\\/]|wxid_|xwechat|users[\\/]|@)',str(info))
    decoded=subprocess.run(['ffmpeg','-nostdin','-xerror','-loglevel','error','-threads','1','-i',str(video),'-progress','pipe:1','-f','null','-'],
        capture_output=True,check=True,text=True)
    frames=int(re.findall('(?m)^frame= *([0-9]+)',decoded.stdout)[-1])
    assert frames==edit['frames'] and not decoded.stderr
    check=dict(zip=sha(z),size=z.stat().st_size,files=expected,crc=True,probe=info,audio=sound,decoded=frames,clips=len(edit['clips']),models={})
    print('ZIP',z.stat().st_size,'frames',frames,'decode OK',flush=True)
    from tools import regress
    label='eng-package-'+datetime.now().strftime('%Y%m%d-%H%M%S')
    scratch=report/label
    args=SimpleNamespace(base=scratch,version=label,fresh=True,mode='standard')
    for n,(entry,h)in originals.items():
        result=regress.evaluate((n,extracted/entry,'auto',h),args)
        folder=scratch/'cases'/n
        assert not result['cache'] and result['state']=='exported',result.get('message')
        assert all(abs(a-b)<.01 for a,b in zip(result['size'],dims[n],strict=True))
        assert all(q['status']=='ok' for q in result['checks'])
        receipt=load(folder/'decision.json')
        assert receipt['model']==h and receipt['status']=='review' and not receipt['blocks']
        audit=load(folder/'dxf-audit.json')
        assert not audit['errors'] and not audit['absent']
        control=load(base/'cases'/n/'test.json')
        assert result['values']==control['values']
        e=load(folder/'engineering.json')
        ds=e['dimensions']+e['overview']
        if n=='REF-counter':
            assert any(d['label']=='沉孔深' and abs(d['value']-6)<.01 and d['id']==load(Path('out/take4/export.json'))['target'] for d in ds)
            assert any(d.get('reference') and abs(d['value']-14)<.01 for d in ds)
        if n=='REF-flange':
            assert any('等分' in d['label']and abs(d['value']-60)<.05 for d in ds)
            assert any('分度圆' in d['label']and abs(d['value']-120)<.01 for d in ds)
        check['models'][entry]={k:result[k]for k in ('sha256','size','pages','dimensions','seconds','checks','cache')}
        print(n,result['size'],result['pages'],result['dimensions'],receipt['status'],flush=True)
        gc.collect()
    check['run']=label
    (report/'package-voice.json').write_text(json.dumps(check,ensure_ascii=False,indent=2),encoding='utf8')
    print('SHA-256',check['zip'])
if __name__=='__main__':deliver(*sys.argv[1:])
