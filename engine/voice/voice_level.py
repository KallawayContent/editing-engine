"""voice_level.py (VOICE.wav | --timeline TIMELINE.json SOURCE) --target (-14 | refs.json) [--write OUT.wav] [--tp -1]
THE VOICE AT THE TARGET LOUDNESS, BEFORE THE RENDER.

It rebuilds the voice from the timeline clips with their gain_db (or reads a voice file), measures it and sets it to the target:
- the target comes from the REFERENCES (measure_refs.py -> refs.json "target_lufs"), or a number. A fixed target is a trap: one test
  shipped -24.2 LUFS against references at -14.2, a 10 dB gap.
- one meter for everything: ffmpeg ebur128 (loudlib.py), with the true peak.
- --write makes the levelled voice file: the gain, then a limiter at the true-peak ceiling (--tp, default -1 dBTP) only where a peak would
  pass it; then it measures the result and corrects once more (a limiter that works hard takes a little loudness away).
The sounds (SFX) go on top later at their level UNDER the voice (in one test about 24 dB under), so they add almost nothing to the integrated
loudness; mix_check.py checks the rendered mix anyway.

--timeline: a JSON with "clips": [{"src_in", "src_out", "gain_db" (optional)}] (the cut's timeline.json), cut from SOURCE in order.
OUTPUT (stdout JSON): {"voice_lufs", "target_lufs", "target_from", "gain_db", "tp_before", "tp_after_gain_no_limiter", "limiter_needed",
                       "written": {"file", "I", "TP", "LRA", "off_target_lu"}}
Licences: ffmpeg only (a separate program). Run: ee engine/voice/voice_level.py voice.wav --target refs.json --write voice_levelled.wav
"""
import argparse, json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import loudlib as LL

ap = argparse.ArgumentParser()
ap.add_argument("voice", nargs="?"); ap.add_argument("--timeline", nargs=2, metavar=("TIMELINE", "SOURCE"))
ap.add_argument("--target", required=True); ap.add_argument("--write"); ap.add_argument("--tp", type=float, default=-1.0)
a = ap.parse_args()

tmp = tempfile.mkdtemp(prefix="voice_level_")
if a.timeline:   # rebuild the voice from the clips, with ffmpeg
    TL = json.load(open(a.timeline[0])); parts = []
    for k, c in enumerate(TL["clips"]):
        p = os.path.join(tmp, f"c{k:03d}.wav")
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str(c["src_in"]), "-to", str(c["src_out"]), "-i", a.timeline[1], "-vn",
                        "-ac", "1", "-ar", "48000", "-af", f"volume={c.get('gain_db', 0)}dB", "-c:a", "pcm_f32le", p], check=True)
        parts.append(p)
    lst = os.path.join(tmp, "list.txt"); open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
    src = os.path.join(tmp, "voice.wav")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c:a", "pcm_f32le", src], check=True)
elif a.voice: src = a.voice
else: sys.exit("give VOICE or --timeline TIMELINE SOURCE")

target, frm = LL.target_from(a.target)
m = LL.measure(src)
gain = target - m["I"]
res = dict(voice=src if not a.timeline else f"rebuilt from {a.timeline[0]}", voice_lufs=m["I"], voice_lra=m["LRA"], target_lufs=target, target_from=frm,
           gain_db=round(gain, 2), tp_before=m["TP"], tp_after_gain_no_limiter=round(m["TP"] + gain, 1), limiter_needed=m["TP"] + gain > a.tp)
if a.write:
    g = gain
    for _ in range(3):
        LL.apply_gain(src, a.write, g, a.tp)
        w = LL.measure(a.write)
        if abs(w["I"] - target) <= 0.2: break
        g += target - w["I"]
    res["written"] = dict(file=a.write, gain_db=round(g, 2), I=w["I"], TP=w["TP"], LRA=w["LRA"], off_target_lu=round(w["I"] - target, 1))
print(json.dumps(res, indent=1))
