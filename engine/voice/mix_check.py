"""mix_check.py RENDER.mp4 --target (-14 | refs.json) [--tol 1.0] [--tp -1] [--fix OUT.mp4]
THE FINAL MIX LOUDNESS CHECK, on the delivered file (frames are not touched).

A check against fixed numbers (for example -24 LUFS, then a loudness boost) misses the style. Here the target comes from the references
(measure_refs.py), so a style with quiet references stays quiet and a loud one is loud.

PASS = integrated loudness within --tol LU of the target AND true peak at or under --tp dBTP (default -1; measured references peak at
-0.2 to -0.7 dBTP, so -1 is a safe ceiling for the app's re-encode).
--fix OUT.mp4: the video stream copied unchanged; the audio gets the gain + a true-peak limiter (loudlib.apply_gain), measured again, and
corrected once more when it is still more than 0.2 LU off.
OUTPUT (stdout JSON + exit code 0 = PASS, 1 = FAIL): {"file", "I", "LRA", "TP", "S_max", "target", "off_lu", "gain_db_to_fix", "pass", "fixed": {...}}
Licences: ffmpeg only. Run: ee engine/voice/mix_check.py render.mp4 --target refs.json --fix "render fixed.mp4"
"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import loudlib as LL

ap = argparse.ArgumentParser()
ap.add_argument("render"); ap.add_argument("--target", required=True); ap.add_argument("--tol", type=float, default=1.0)
ap.add_argument("--tp", type=float, default=-1.0); ap.add_argument("--fix")
a = ap.parse_args()
target, frm = LL.target_from(a.target)
m = LL.measure(a.render)
off = m["I"] - target
res = dict(file=a.render, **m, target=target, target_from=frm, off_lu=round(off, 1), gain_db_to_fix=round(-off, 1),
           pass_loudness=abs(off) <= a.tol, pass_true_peak=m["TP"] <= a.tp)
res["pass"] = res["pass_loudness"] and res["pass_true_peak"]
if a.fix and not res["pass"]:
    g = -off
    for _ in range(3):
        LL.apply_gain(a.render, a.fix, g, a.tp)
        w = LL.measure(a.fix)
        if abs(w["I"] - target) <= 0.2: break
        g += target - w["I"]
    res["fixed"] = dict(file=a.fix, gain_db=round(g, 2), I=w["I"], TP=w["TP"], LRA=w["LRA"], off_lu=round(w["I"] - target, 1),
                        pass_=abs(w["I"] - target) <= a.tol and w["TP"] <= a.tp)
print(json.dumps(res, indent=1))
sys.exit(0 if res["pass"] or res.get("fixed", {}).get("pass_") else 1)
