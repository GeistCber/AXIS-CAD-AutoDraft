"""Time original Mandarin voice-over against a measured AXIS edit. Never modifies the input."""
from pathlib import Path
import argparse, json, subprocess, re, hashlib, math
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RATE = 48000
# One short utterance per camera shot. Numbers are spoken as measurements in Mandarin.
MAIN = {
    "01": "用轴线，把模型转成工程图。",
    "02": "先导入这件法兰。",
    "orbit": "转动模型，看清孔壁。",
    "03": "选中孔组，六个安装孔同时亮起。",
    "04": "分度圆直径一百二十毫米。",
    "05": "看引线，六个孔的直径都是八毫米。",
    "06": "从圆心看，相邻两孔的夹角正好六十度。",
    "07": "换成这块板，沉孔有多深？",
    "08": "沿着孔轴剖开，就能看到里面的台肩。",
    "09": "上面是大孔，下面的小孔贯穿底面。",
    "10": "入口到台肩的距离，就是沉孔深度，六毫米。",
    "11": "试着隐藏这条尺寸。",
    "12": "系统会暂停导出，保留上一份可用的图纸。",
    "13": "点击定位，回到孔壁，再恢复标注。",
    "14": "阻断解除，还有两项需要人工复核。",
    "15": "导出审阅稿，图纸和孔表一起保存。",
    "16": "接着，在绘图软件里打开图纸。",
    "immediate": "三张图，九个原生尺寸，直接显示。",
    "import-detail": "放大标注，还是六毫米。",
    "native": "保存后再打开，选中尺寸，查看图层和属性。",
    "finish": "尺寸可以编辑。轮廓改动后，请重新出图复核。",
}

def run(args, data=None):
    result = subprocess.run(args,input=data,capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.decode('utf8','replace')[-900:])
    return result

def read(path):
    return json.loads(path.read_bytes())

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def save(path, obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')

def synthesize(texts, model, cache):
    import soundfile as sf
    import sherpa_onnx as sr
    files = ["model.onnx", "lexicon-zh.txt", "tokens.txt","voices.bin","lexicon-us-en.txt"]
    if not all((model/name).exists() for name in files):
        raise FileNotFoundError("Install kokoro-multi-lang-v1_0 in the local voice cache")
    source = [str(model/name) for name in files]
    cache.mkdir(parents=True,exist_ok=True)
    spec = sr.OfflineTtsKokoroModelConfig(model=source[0], tokens=source[2],
            lexicon=source[4]+','+source[1], voices=source[3])
    cfg = sr.OfflineTtsConfig(model=sr.OfflineTtsModelConfig(kokoro=spec,num_threads=3))
    if not cfg.validate():
        raise ValueError("Voice runtime configuration")
    runtime = None
    for text in texts:
        filename = cache/(hashlib.sha256(('v1-sid50-'+text).encode()).hexdigest()+'.wav')
        if not filename.exists():
            if runtime is None: runtime=sr.OfflineTts(cfg)
            made=runtime.generate(text,sid=50,speed=1.01)
            sf.write(filename, made.samples, made.sample_rate, subtype='FLOAT')
        x,sr0=sf.read(filename,dtype='float32')
        if sr0!=24000 or not np.isfinite(x).all():raise ValueError(filename)
        # Leave safety margins on both ends, including unvoiced final consonants.
        active=np.flatnonzero(np.abs(x)>.004)
        if len(active)<100:raise ValueError(text)
        x=np.pad(x[max(0,active[0]-int(sr0*.055)):active[-1]+int(sr0*.09)],(600,800))
        yield x, sr0,filename

def tempo(data,sr0,factor):
    args=['ffmpeg','-nostdin','-loglevel','error','-f','f32le','-ar',str(sr0),'-ac','1','-i','-',
          '-af','atempo=%.6f,aresample=%d,highpass=f=70'%(factor,RATE),
          '-ac','1','-ar',str(RATE),'-f','f32le','-']
    x=np.frombuffer(run(args,data.tobytes()).stdout,dtype='<f4').copy()
    # Equalize active speech, not the duration of the gaps around each line.
    win=RATE//50
    rms=np.sqrt(np.mean(x[:(len(x)//win)*win].reshape(-1,win)**2,axis=1))
    active=rms[rms>max(rms)*.09]
    x*=.119/np.sqrt(np.mean(active**2))
    ramp=np.linspace(0,1,int(RATE*.009))
    x[:len(ramp)]*=ramp
    x[-len(ramp):]*=ramp[::-1]
    return x

def normalize(data, where):
    source=['ffmpeg','-nostdin','-hide_banner','-f','f32le','-ar',str(RATE),'-ac','1','-i','-']
    buf=data.astype('<f4').tobytes()
    settings='loudnorm=I=-16.5:LRA=7:TP=-2.4'
    stats=run(source+['-af',settings+':print_format=json','-f','null','-'],buf).stderr
    meta=json.loads(re.findall(rb'\{[^{}]+\}',stats)[-1])
    values=':'.join('measured_'+field+'='+meta['input_'+field.lower()] for field in ('I','LRA','TP','thresh'))
    fx=settings+':'+values+':offset='+meta['target_offset']+':linear=true:print_format=json'
    final=run(source+['-af',fx,'-ar',str(RATE),'-c:a','pcm_s24le',str(where)],buf)
    return json.loads(re.findall(rb'\{[^{}]+\}',final.stderr)[-1])

def inspect_audio(movie,edit,ref=None):
    """Decode and meter every exported shot independently of the pre-mux WAV."""
    tracks=json.loads(run(['ffprobe','-v','error','-show_streams','-of','json',str(movie)]).stdout)['streams']
    if len(tracks)!=2 or [s["codec_type"] for s in tracks]!=["video","audio"]:
        raise ValueError("Expected one picture track followed by a narration track")
    video,audio=tracks
    assert video['codec_name']=='h264' and audio['codec_name']=='aac'
    assert int(audio['sample_rate'])==RATE and audio['disposition']['default']==1
    assert abs(float(video['duration'])-float(audio['duration']))<1/24
    if ref:
        assert digest(ref)==edit['sourceMovie']
        def elementary(p):
            return run(['ffmpeg','-v','error','-i',str(p),'-map','0:v:0','-c','copy',
                        '-f','hash','-hash','SHA256','-']).stdout
        assert elementary(ref)==elementary(movie)
    base=['ffmpeg','-nostdin','-hide_banner','-xerror','-threads','1','-i',str(movie),'-map','0:a:0']
    decoded=run(base+['-loglevel','error','-ar',str(RATE),'-ac','1','-f','f32le','-'])
    samples=np.frombuffer(decoded.stdout,dtype='<f4')
    duration=len(samples)/RATE
    assert not decoded.stderr and np.isfinite(samples).all() and abs(duration-edit['seconds'])<1/24
    meter=run(base+['-af','loudnorm=I=-16.5:LRA=7:TP=-2.4:print_format=json','-f','null','-'])
    values=json.loads(re.findall(rb'\{[^{}]+\}',meter.stderr)[-1])
    integrated=float(values['input_i'])
    peak=float(values['input_tp'])
    assert -19<integrated<-14 and peak<-.8
    levels=[]
    def level(y):
        return 20*np.log10(np.maximum(1.e-8,np.sqrt(np.mean(y**2,axis=-1))))
    win=RATE//50
    activity=level(samples[:(len(samples)//win)*win].reshape(-1,win))>-43
    longest=max(np.diff(np.r_[-1,np.flatnonzero(activity),len(activity)])-1)/50
    for c,s in zip(edit['clips'],edit['narration'],strict=True):
        start,end=s['start'],s['end']
        assert c['source']==s['source'] and c['start']<=start<end<=c['start']+c['frames']/24
        y=samples[round(start*RATE):round(end*RATE)]
        db=float(level(y))
        seconds=float(activity[round(start*50):round(end*50)].sum())/50
        assert db>-32 and seconds>=.55 and seconds>=(end-start)*.33,(s,db,seconds)
        levels.append(dict(source=c['source'],spoken=seconds,rms=round(db,2),start=start,end=end,text=s['text']))
    assert longest<2.1 and len(levels)==len(edit['clips'])
    return dict(sha=digest(movie),inputLUFS=integrated,peakDBTP=peak,decodedSeconds=duration,
                maxPause=round(float(longest),2),lines=levels,sampleRate=RATE,
                videoStreamVerified=ref is not None)

def narrate(src,dest,model,cache):
    edit=read(src/'edit.json')
    clips=edit['clips']
    video=src/'作品演示.mp4'
    dest.mkdir(exist_ok=False,parents=True)
    track=np.zeros(round(RATE*edit['seconds']),np.float32)
    text=[c['speech'] if 'speech' in c else MAIN[c['source']] for c in clips]
    assert len(clips)==len(text) and all(text)
    cues=[]
    for c,line,(x,sr0,f) in zip(clips,text,synthesize(text,model,cache),strict=True):
        available=c['frames']/24
        raw=len(x)/sr0
        room=available-.34
        factor=max(.94, min(1.02,raw/(available-.56)),raw/room)
        y=tempo(x,sr0,factor)
        dur=len(y)/RATE
        silence=available-dur
        start=c['start']+min(.34,silence*.43)
        print('%14s %.2f s / %.2f s   x%.3f  %s'%(c['source'],raw,available,factor,line),flush=True)
        if silence<.18:raise ValueError('Shorten '+line)
        k=round(start*RATE)
        track[k:k+len(y)]=y
        cues.append(dict(source=c['source'],text=line,start=round(start,4),end=round(start+dur,4),
                         rate=round(factor,3),wav=digest(f)))
    mix=dest/'voice.wav'
    norm=normalize(track,mix)
    target=dest/'作品演示.mp4'
    run(['ffmpeg','-nostdin','-v','error','-i',str(video),'-i',str(mix),'-map','0:v:0','-map','1:a:0',
         '-map_metadata','-1','-c:v','copy','-c:a','aac','-b:a','160k','-ar',str(RATE),
         '-metadata:s:a:0','language=zho','-disposition:a:0','default','-movflags','+faststart',str(target)])
    edit.update(narration=cues,normalize=norm,sourceMovie=digest(video),audioModel=model.name,speaker=50,
                audioModelSHA=digest(model/'model.onnx'),movie=digest(target))
    save(dest/'edit.json',edit)
    audit=inspect_audio(target,edit,video)
    save(dest/'audio-check.json',audit)
    print('Mix',audit['inputLUFS'],audit['peakDBTP'],audit['maxPause'],len(audit['lines']))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('input')
    parser.add_argument('output')
    parser.add_argument('--model',type=Path,default=ROOT/'.cache/kokoro-multi-lang-v1_0')
    parser.add_argument('--cache',type=Path,default=ROOT/'.cache/kokoro-clips')
    args=parser.parse_args()
    narrate(ROOT/'out'/args.input,ROOT/'out'/args.output,args.model,args.cache)
