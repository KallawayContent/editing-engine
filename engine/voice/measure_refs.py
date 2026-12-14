"""measure_refs.py OUT.json REF1.mp4 [REF2.mp4 ...] [--voice-windows]
THE LOUDNESS TARGET FROM THE REFERENCE VIDEOS (not a fixed number). A fixed target once delivered a mix at -24 LUFS while the
references sat near -14: the target must come from them.

For each reference: integrated loudness (LUFS), loudness range (LRA), true peak (dBTP), the loudest 3 s. The target = the MEDIAN integrated
loudness of the references (a talking-head reel is mostly voice, so the mix target is also the voice target before the sounds go in).
OUT.json = {"refs": [{"file", "I", "LRA", "TP", "S_max", "dur"}], "target_lufs", "spread_lu" (max - min), "tp_max", "note"}
Run: ee engine/voice/measure_refs.py refs_loudness.json path/to/refs/*.mp4      (only ffmpeg is used)
"""
import json, os, statistics, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import loudlib as LL

out, files = sys.argv[1], [f for f in sys.argv[2:] if not f.startswith("--")]
rows = []
for f in files:
    m = LL.measure(f); m["file"] = os.path.basename(f); rows.append(m)
    print(f'{m["I"]:6.1f} LUFS  LRA {m["LRA"]:4.1f}  TP {m["TP"]:5.1f} dBTP  S_max {m["S_max"]}  {m["dur"]} s  {m["file"]}')
I = [r["I"] for r in rows]
res = dict(refs=rows, target_lufs=round(statistics.median(I), 1), spread_lu=round(max(I) - min(I), 1), tp_max=max(r["TP"] for r in rows),
           note="target = the median integrated loudness of the references (ffmpeg ebur128, BS.1770-4)")
json.dump(res, open(out, "w"), indent=1)
print(f'target {res["target_lufs"]} LUFS (median of {len(rows)}; spread {res["spread_lu"]} LU; highest true peak {res["tp_max"]} dBTP) -> {out}')
