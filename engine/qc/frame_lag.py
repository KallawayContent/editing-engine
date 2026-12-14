"""frame_lag.py A.mp4 B.mp4 [--json OUT.json] -- IS VERSION A FRAME-EXACT WITH VERSION B? (engine/qc)

Use it on every new version that should keep the picture timing of the old one (a blur pass, a regrade, a loudness pass, a new
subtitle layer): any part that runs late or early shows here, which a check of the plan cannot see.
How: both videos as 72 px wide grey frames; the motion of each frame (the mean change from the frame before) over the whole frame;
for each 2 s window the lag of A against B (-6..+6 frames) whose motion curves match best; and how many of the 25 biggest picture
changes (the cuts) fall on the same frames. FRAME-EXACT = every window at lag 0 and 22+ of the 25 cuts on the same frames.
Exit 0 = frame-exact, 1 = not, 2 = a usage error.
Why: a blur pass once made the picture run 4 frames late, and the result had visibly sloppy frames. An older version of this check
looked at a fixed centre crop (the face and neck at 1080 x 1920); this one uses the whole frame at any size, and reports the windows
that are off with their times. Run: ee engine/qc/frame_lag.py A.mp4 B.mp4
Licence: numpy (BSD), ffmpeg (called as a program)."""
import json, subprocess, sys
import numpy as np


def frames(p, w=72):
    pr = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate", "-of", "json", p],
                        capture_output=True, text=True)
    s = json.loads(pr.stdout)["streams"][0]
    h = int(round(w * s["height"] / s["width"] / 2)) * 2
    a, b = s["r_frame_rate"].split("/")
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-vf", f"scale={w}:{h}:flags=area,format=gray", "-fps_mode", "passthrough",
                        "-f", "rawvideo", "-"], capture_output=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(-1, h, w).astype(np.float32), float(a) / float(b)


def main():
    a_ = sys.argv[1:]
    if len(a_) < 2:
        print(__doc__); sys.exit(2)
    out_json = a_[a_.index("--json") + 1] if "--json" in a_ else None
    (A, fa), (B, fb) = frames(a_[0]), frames(a_[1])
    if A.shape[1:] != B.shape[1:]:
        print(f"the two videos have other shapes ({A.shape[1:]} vs {B.shape[1:]}): compare renders of the same size"); sys.exit(2)
    n = min(len(A), len(B))
    da = np.abs(np.diff(A[:n], axis=0)).mean((1, 2)); db = np.abs(np.diff(B[:n], axis=0)).mean((1, 2))
    win = int(round(2 * fa)); M = 6
    lags = []
    for s in range(0, n - win - 2 * M, win):
        seg_a = da[s + M:s + M + win]
        if seg_a.max() < 0.5:            # a still window: no motion to compare
            lags.append((round(s / fa, 2), None)); continue
        best = min(range(-M, M + 1), key=lambda L: np.abs(seg_a - db[s + M + L:s + M + win + L]).mean())
        lags.append((round(s / fa, 2), best))
    k = min(25, max(1, n // 10))
    pa, pb = set(np.argsort(da)[-k:].tolist()), set(np.argsort(db)[-k:].tolist())
    same = len(pa & pb)
    off = [(t, L) for t, L in lags if L not in (0, None)]
    exact = not off and same >= int(0.88 * k) and len(A) == len(B)
    print(f"frames {len(A)} / {len(B)} ({fa:g} / {fb:g} fps)")
    print("lag of A against B by 2 s window (time: frames): " + ", ".join(f"{t}:{'-' if L is None else L}" for t, L in lags))
    print(f"the {k} biggest picture changes on the same frames: {same} of {k}"
          + ("" if pa == pb else f" (only A: {sorted(pa - pb)[:8]}, only B: {sorted(pb - pa)[:8]})"))
    print("FRAME-EXACT" if exact else "NOT FRAME-EXACT: " + ("; ".join(f"{L:+d} frames at {t} s" for t, L in off[:10]) or "the cuts or the frame counts differ"))
    if out_json:
        json.dump({"frames": [len(A), len(B)], "lags": lags, "cuts_same": same, "cuts_n": k, "exact": exact,
                   "off": off, "only_a": sorted(pa - pb), "only_b": sorted(pb - pa)}, open(out_json, "w"), indent=1)
    sys.exit(0 if exact else 1)


if __name__ == "__main__":
    main()
