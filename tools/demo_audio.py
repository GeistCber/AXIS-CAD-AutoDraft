"""Original local instrumental bed, interaction cues, optional Windows narration."""
import sys, subprocess, shutil, wave, math
import numpy as np
from demo_story import CACHE,LINES,SHOTS,LENGTH

SR=48000
N=SR*LENGTH
rng=np.random.default_rng(132)
def save(name,data):
    with wave.open(str(CACHE/(name+".wav")),"wb") as w:
        w.setparams((2,2,SR,0,'NONE','NONE'))
        w.writeframes((np.clip(data,-.98,.98)*32767).astype('<i2').tobytes())

def voices():
    output=CACHE/"speech"
    output.mkdir(exist_ok=True)
    cmd="""$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Speech
$s=New-Object System.Speech.Synthesis.SpeechSynthesizer
if ($s.GetInstalledVoices().VoiceInfo.Name -contains 'Microsoft Yaoyao') {$s.SelectVoice('Microsoft Yaoyao')}
$s.Rate=1
Write-Output $s.Voice.Name
"""
    for i,(_,_,_,_,text) in enumerate(LINES):
        dest=output/f"{i:02d}.wav"
        cmd+="$s.SetOutputToWaveFile('"+str(dest).replace("'","''")+"')\n$s.Speak('"+text.replace("'","''")+"')\n$s.SetOutputToNull()\n"
    cmd+="$s.Dispose()"
    subprocess.run([shutil.which('pwsh') or 'powershell','-NoProfile','-Command',cmd],check=True)
    speech=np.zeros(N,dtype=np.float32)
    for i,(start,_,_,_,_) in enumerate(LINES):
        end=LINES[i+1][0] if i+1<len(LINES) else LENGTH
        path=output/f"{i:02d}.wav"
        def read(rate):
            return np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(path),'-af',f'highpass=f=85,lowpass=f=9400,acompressor=threshold=0.15:ratio=2.2:attack=8:release=90,atempo={rate:.5f}','-ar',str(SR),'-ac','1','-f','f32le','-']),dtype='<f4')
        samples=read(1)
        active=np.where(abs(samples)>.0014)[0]
        assert len(active)>0
        rate=max(.975,min(1.25,(active[-1]-active[0])/SR/(end-start-.56)))
        samples=read(rate)
        active=np.where(abs(samples)>.0014)[0]
        samples=samples[max(0,active[0]-1680):active[-1]+4800]
        t0=round((start+.24)*SR)
        assert t0+len(samples)<(end-.08)*SR,(i,len(samples)/SR,end-start)
        samples=samples*min(.127/max(.002,np.mean(samples**2)**.5),.80/max(abs(samples)))
        speech[t0:t0+len(samples)]=samples
        print(i,round(len(samples)/SR,2),"s",flush=True)
    return speech

def score():
    mix=np.zeros((N,2),dtype=np.float32)
    def add(start,y,level=1,pan=0):
        n=int(start*SR)
        if n>=N:return
        y=y[:N-n]
        mix[n:n+len(y),0]+=y*level*math.sqrt(1-pan)
        mix[n:n+len(y),1]+=y*level*math.sqrt(1+pan)
    def tspan(s):
        return np.arange(round(s*SR))/SR
    def note(start,midi,length,level,pan=0,pad=False):
        t=tspan(length)
        z=t*math.tau*440*2**((midi-69)/12)
        if pad:
            env=(1-np.exp(-t*4))*np.minimum(1,(length-t)*1.5)
            y=.62*np.sin(z)+.38*np.sin(z*1.002)+.15*np.sin(2*z)
        else:
            env=(1-np.exp(-t*170))*np.exp(-t*4.8/length)*np.minimum(1,(length-t)*13)
            y=np.sin(z+.44*np.sin(z*2)*np.exp(-t*6))+.17*np.sin(2.006*z)*np.exp(-t*4)+.052*np.sin(3.97*z)*np.exp(-t*13)
        add(start,y*env,level,pan)
        if not pad:add(start+.469,y*env,level*.145,-pan)
    beat=60/96
    # D major, sixteenth-note delayed electric keys against a restrained bass.
    chords=[(38,57,61,64,66),(33,57,59,61,64),(35,54,57,61,62),(31,55,59,62,69)]
    motifs=[[2,4,1,3,2],[3,1,2,4,1],[2,3,4,2,1],[3,4,2,3,1]]
    for j in range(31):
        pos=j*4*beat
        c=chords[j%4] if j<29 else chords[0]
        for i,m in enumerate(c[1:]):
            note(pos+.06*i,m,3.15,.021,(-.6,.3,-.3,.6)[i],True)
        note(pos,c[0],2.6,.093)
        if 1<j<28:
            note(pos+2.5*beat,c[0]+12,1.4,.047,.1)
        if j%2==0 or j<2 or j>28:
            for k,t in enumerate([0,.75,1.5,2.5,3.25]):
                if j>28 and k>1:continue
                note(pos+beat*t,c[motifs[j%4][k]]+(12 if k in (1,3) else 0),1.56,.033 if k else .047,(-.27,.31,.2,-.34,.1)[k])
        else:
            note(pos+1.5*beat,c[4],1.6,.038,-.13)
            note(pos+2.25*beat,c[3],1.55,.035,.26)
    for i in range(8,116):
        x=i*beat
        if i%2==0:
            t=tspan(.34)
            add(x,np.sin(math.tau*(49*t+1.5*(1-np.exp(-t*42))))*np.exp(-t*15)*np.minimum(1,t*600),.087)
        if i%4 in (1,3):
            t=tspan(.105)
            add(x,(np.sin(t*math.tau*705)+rng.normal(0,.35,len(t)))*np.exp(-t*55),.023,.18)
        t=tspan(.135)
        noise=rng.normal(0,1,len(t)+1)
        add(x+.5*beat,np.diff(noise)*np.exp(-t*54),.008,-.34)
    for t,_,_,click in np.load(SHOTS/"events.npy"):
        if click:
            s=tspan(.074)
            add(t,(np.sin(s*math.tau*1090)+.32*np.sin(s*math.tau*1750))*np.exp(-s*87),.054)
    for t in [5,27.16,48.55,58.6,68.2]:
        note(t,78,.82,.028,-.3)
        note(t+.13,81,.83,.023,.3)
    t=tspan(LENGTH)
    mix*=np.minimum(1,np.minimum(t/.48,(LENGTH-t)/2.35))[:,None]
    return mix

if __name__=="__main__":
    speech=voices()
    music=score()
    save("instrumental",music*.93)
    save("commentary",music*.31+speech[:,None])

