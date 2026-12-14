"""still_time.py -- does our video stand still longer than the inspiration video? (METHOD.md A11)

A card that comes in right and then freezes for 4 seconds, while only the captions change, looks dead next to an inspiration video whose
cards keep moving. The entrance checks (events, ink) do not see it, so this check measures it directly.

For each video: the mean absolute difference of each frame from the frame before, inside a zone (the graphics zone: by default the whole
frame; for a split layout the top panel, e.g. --zone 0.09,0.62), at 270 px wide, grey. A frame with a difference under --thr (0.25 grey
levels) is STILL. A run of still frames of --min seconds (1.0) or more = a still run. Keep the captions outside the zone when you can:
a screen where only the captions change still reads as "nothing is happening".

The check (ours vs the inspiration video):
  FAIL  ours' longest still run > the inspiration video's longest x 1.5 (at least + 0.5 s)
  FAIL  ours' still share > the inspiration video's share + 10 points
  WARN  every run of ours longer than the inspiration video's longest run (listed with its times)
The first test that needed it: the inspiration video was still 8 % of the time (the longest run 1.8 s); our first edit 62 % (15 runs, the
longest 9.7 s): its cards had the right entrance and then froze.

Usage: ee still REF OURS [--zone Y0,Y1] [--thr 0.25] [--min 1.0] [--out still_time.json]
Exit 0 = pass, 1 = FAIL."""
import argparse, json, sys
import cv2, numpy as np


def diffs(path, y0, y1):
    cap = cv2.VideoCapture(path); fps = cap.get(cv2.CAP_PROP_FPS) or 24000 / 1001; prev = None; d = []
    while True:
        ok, fr = cap.read()
        if not ok: break
        H, W = fr.shape[:2]; z = fr[int(y0 * H):int(y1 * H)]
        z = cv2.cvtColor(cv2.resize(z, (270, max(1, int(270 * z.shape[0] / W))), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY).astype(np.float32)
        d.append(0.0 if prev is None else float(np.abs(z - prev).mean())); prev = z
    if not d: sys.exit(f"cannot read {path}")
    return np.array(d), fps


def runs(d, fps, thr, min_s):
    out, s = [], None
    for i, v in enumerate(list(d < thr) + [False]):
        if v and s is None: s = i
        if not v and s is not None:
            if (i - s) / fps >= min_s: out.append([round(s / fps, 2), round(i / fps, 2)])
            s = None
    tot = len(d) / fps; still = sum(b - a for a, b in out)
    return dict(seconds=round(tot, 2), still_s=round(still, 2), still_share=round(still / tot, 3), runs=out,
                longest_s=round(max([b - a for a, b in out] or [0.0]), 2))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("ref"); ap.add_argument("ours")
    ap.add_argument("--zone", default="0,1"); ap.add_argument("--thr", type=float, default=0.25); ap.add_argument("--min", type=float, default=1.0)
    ap.add_argument("--out")
    a = ap.parse_args(); y0, y1 = (float(x) for x in a.zone.split(","))
    R = runs(*diffs(a.ref, y0, y1), a.thr, a.min); O = runs(*diffs(a.ours, y0, y1), a.thr, a.min)
    limit = round(max(R["longest_s"] * 1.5, R["longest_s"] + 0.5), 2)
    fails, warns = [], []
    if O["longest_s"] > limit: fails.append(f"ours' longest still run {O['longest_s']} s > {limit} s (the inspiration video's longest {R['longest_s']} s x 1.5, at least + 0.5 s)")
    if O["still_share"] > R["still_share"] + 0.10:
        fails.append(f"ours is still {O['still_share']:.0%} of the time > the inspiration video's {R['still_share']:.0%} + 10 points")
    for s, e in O["runs"]:
        if e - s > R["longest_s"]: warns.append(f"{s:.2f}-{e:.2f} s still for {e - s:.2f} s (the inspiration video's longest: {R['longest_s']} s)")
    res = dict(zone=[y0, y1], thr=a.thr, min_s=a.min, ref=R, ours=O, limit_s=limit, fails=fails, warns=warns, verdict="FAIL" if fails else "PASS")
    for name, X in (("the inspiration video", R), ("ours", O)):
        print(f"{name}: {X['seconds']} s; still (runs of {a.min} s+) {X['still_s']} s = {X['still_share']:.0%} in {len(X['runs'])} runs; longest {X['longest_s']} s")
    for w in warns: print("WARN", w)
    for f in fails: print("FAIL", f)
    print("VERDICT", res["verdict"])
    if a.out: json.dump(res, open(a.out, "w"), indent=1)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
