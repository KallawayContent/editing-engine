"""event_sounds.py -- IS THERE A SOUND AT EACH PICTURE EVENT of a reference? (rea-video alone lists only some sounds: in one
test it listed 2 of 5 and missed the loudest, 13 dB over the voice). Every picture event (engine/qc/events.py) gets the jump
of the NON-VOICE sound (rea-video stems effects + music) at that frame; > 12 dB = "SOUND". Run it on every reference after rea-video; its list,
plus the effects-track scan, is the sound list (rea-video alone is not). Usage: ee refsounds PROJECT_FOLDER (it needs ref/<r>.mp4 + ref/rea/<r>/stems from `ee analyze`)."""
import subprocess,sys,json,numpy as np
import os, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import paths  # noqa: E402,F401
sys.path.insert(0, os.path.join(paths.ENGINE, "qc")); import events  # noqa: E402
T=sys.argv[1]; SR=48000; H=0.01
def pcm(p): return np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i",p,"-ac","1","-ar",str(SR),"-f","f32le","-"],capture_output=True).stdout,np.float32)
def env(x):
    n=len(x)//int(H*SR); return 20*np.log10(np.sqrt((x[:n*int(H*SR)].reshape(n,-1)**2).mean(1))+1e-9)
out={}
import glob, os
REFS=[(os.path.basename(p)[:-4], int(float(subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",p],capture_output=True,text=True).stdout))) for p in sorted((q for q in glob.glob(f"{T}/ref/r*.mp4") if re.fullmatch(r"r\d+\.mp4", os.path.basename(q))), key=lambda q: int(os.path.basename(q)[1:-4]))]  # r10 and up too
for r,dur in REFS:
    fx_,mu_=pcm(f"{T}/ref/rea/{r}/stems/effects.wav"),pcm(f"{T}/ref/rea/{r}/stems/music.wav"); n_=min(len(fx_),len(mu_))  # stems can differ by a sample (seen on a real reference)
    nv=fx_[:n_]+mu_[:n_]; E=env(nv)
    ev=[]
    for a in range(0,dur,10):
        fps,e=events.scan(f"{T}/ref/{r}.mp4",a,min(dur,a+10)+0.1); ev+= [x for x in e if x["kind"] in ("card / picture","full frame") and a<=x["t"]<a+10]
    seen=set(); rows=[]
    for x in ev:
        k=round(x["t"],1)
        if k in seen: continue
        seen.add(k); i=int(x["t"]/H)
        before=np.median(E[max(0,i-60):max(1,i-5)]); peak=E[max(0,i-3):i+15].max()
        rows.append((float(x["t"]),x["kind"],float(x["share"]),float(peak-before),float(peak)))
    out[r]=rows
    print(f"== {r}: {len(rows)} picture events")
    for t,k,sh,jump,pk in rows: print(f"   {t:6.2f}s {k:14s} {sh:5.1f} %   non-voice sound jump {jump:+5.1f} dB (peak {pk:6.1f})  {'<-- SOUND' if jump>12 else ''}")
json.dump(out,open(f"{T}/ref/picture_events_sound.json","w"),indent=1)
