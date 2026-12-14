"""events.py -- EVERY ENTRANCE AND EXIT, frame by frame (a hook copy once put pictures on frame 0 where the inspiration video cut them in
on frame 7: compare every frame, never a sample; ink_trace measures TEXT only, this tool measures the pictures).

  events.py scan VIDEO [--from S --to S | --whole] [--json OUT.json]  every frame where a part of the picture changes at once (a cut-in, a cut-out,
                                                          a still that changes, a footage cut), with its box and its share of the frame
  events.py pair REF OURS [--from S --to S] [--tol N]     the two lists side by side; each REF event needs an OURS event within N frames
                                                          (default 2) -> "same" / "LATE n frames" / "EARLY" / "MISSING in ours";
                                                          ours with no ref event -> "EXTRA in ours" (check: a footage cut is fine)

An event = a connected area of > 0.4 % of the frame whose colour jumps > 40 (0-255) between two frames. "fill" = the share of its box that
changed: ~1.0 = a card / a picture (a rectangle), low = text. "motion" = the area was not still before or after the jump (a hand, a move). "full frame" (> 60 %) = a footage cut or the hook's end.
Both videos are scaled to 270 x 480 (boxes are given at 1080 x 1920)."""
import argparse, subprocess, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import paths  # noqa: E402,F401
import numpy as np, cv2

SW, SH, K = 270, 480, 4


def frames(path, t0, t1):
    fps = eval(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", path],
                              capture_output=True, text=True).stdout.strip())
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t0), "-to", str(t1), "-i", path, "-vf", f"scale={SW}:{SH}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                         capture_output=True, check=True).stdout
    return fps, np.frombuffer(raw, np.uint8).reshape(-1, SH, SW, 3).astype(np.int16)


def scan(path, t0, t1):
    fps, fr = frames(path, t0, t1); out = []
    for i in range(1, len(fr)):
        d = np.abs(fr[i] - fr[i - 1]).max(2) > 40
        share = d.mean()
        if share < 0.004: continue
        if share > 0.6:
            out.append(dict(f=i + round(t0 * fps), t=round(t0 + i / fps, 3), kind="full frame", share=round(share * 100, 1), box=[0, 0, 1080, 1920], fill=1.0)); continue
        # per pixel: a CUT pixel jumps on this frame and is still on the frame before and the frame after (a moving hand is not still)
        def calm(a_, b_):
            if a_ < 0 or b_ >= len(fr): return np.ones_like(d)
            return np.abs(fr[b_] - fr[a_]).max(2) < 25
        d = d & calm(i - 2, i - 1) & calm(i, i + 1)
        if d.mean() < 0.004: continue
        m = cv2.morphologyEx(d.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        n, lab, st, _ = cv2.connectedComponentsWithStats(m)
        for j in range(1, n):
            x, y, w, h, a = st[j]
            if a < 0.004 * SW * SH: continue
            fill = d[y:y + h, x:x + w].mean()
            # A CUT is one step: the box is still on the frame before the jump and on the frame after it (a moving hand is not)
            def still(a_, b_):
                if a_ < 0 or b_ >= len(fr): return True
                return np.abs(fr[b_, y:y + h, x:x + w] - fr[a_, y:y + h, x:x + w]).mean() < 12
            step = still(i - 2, i - 1) and still(i, i + 1)
            kind = ("card / picture" if fill > 0.55 or a >= 0.03 * SW * SH else "text") if step else "motion"   # a big sparse change (dark still -> dark still, a group leaving) is a picture event too
            out.append(dict(f=i + round(t0 * fps), t=round(t0 + i / fps, 3), kind=kind,
                            share=round(a / (SW * SH) * 100, 1), box=[int(x * K), int(y * K), int(w * K), int(h * K)], fill=round(float(fill), 2)))
    return fps, out


def show(ev):
    return f"f{ev['f']:<4d} {ev['t']:6.2f}s  {ev['kind']:14s} {ev['share']:5.1f} %  box {ev['box']}  fill {ev['fill']}"


def pair(ref, ours, t0, t1, tol):
    fr, R = scan(ref, t0, t1); fo, O = scan(ours, t0, t1)
    R = [e for e in R if e["kind"] in ("card / picture", "full frame")]; O = [e for e in O if e["kind"] in ("card / picture", "full frame")]   # text = ink_trace
    used, rows, bad = set(), [], 0
    for e in R:
        c = [(abs(o["t"] - e["t"]), k) for k, o in enumerate(O) if k not in used and o["kind"] == e["kind"]]
        c = [x for x in c if x[0] <= 0.5]
        if not c:
            rows.append(f"REF  {show(e)}\n     -> MISSING in ours"); bad += 1; continue
        dt, k = min(c); o = O[k]; df = round((o["t"] - e["t"]) * fr)
        if abs(df) > 3 * tol + 6:
            rows.append(f"REF  {show(e)}\n     -> MISSING in ours (nothing within {3 * tol + 6} frames)"); bad += 1; continue
        used.add(k)
        verdict = "same" if abs(df) <= tol else (f"LATE {df} frames" if df > 0 else f"EARLY {-df} frames")
        bad += verdict != "same"
        rows.append(f"REF  {show(e)}\nOURS {show(o)}\n     -> {verdict}")
    for k, o in enumerate(O):
        if k not in used: rows.append(f"OURS {show(o)}\n     -> EXTRA in ours (a footage cut is fine; anything else: does the reference do it?)")
    print("\n".join(rows)); print(f"== {bad} picture events differ ({len(R)} in the reference, {len(O)} in ours)")
    return bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("scan"); a.add_argument("video"); a.add_argument("--from", dest="t0", type=float, default=0); a.add_argument("--to", dest="t1", type=float, default=6)
    a.add_argument("--whole", action="store_true", help="the whole video, in 10 s windows"); a.add_argument("--json", help="also write the events to this JSON file")
    b = sp.add_parser("pair"); b.add_argument("ref"); b.add_argument("ours"); b.add_argument("--from", dest="t0", type=float, default=0)
    b.add_argument("--to", dest="t1", type=float, default=6); b.add_argument("--tol", type=int, default=2)
    x = ap.parse_args()
    if x.cmd == "scan":
        if x.whole:
            dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", x.video],
                                       capture_output=True, text=True).stdout.strip() or 0)
            ev, t = [], 0.0
            while t < dur:
                fps, e = scan(x.video, t, min(dur, t + 10) + 0.1); ev += [y for y in e if t <= y["t"] < t + 10]; t += 10
        else:
            fps, ev = scan(x.video, x.t0, x.t1)
        print(f"{fps:.2f} fps"); print("\n".join(show(e) for e in ev))
        if x.json:
            with open(x.json, "w", encoding="utf-8") as f:
                json.dump(dict(video=x.video, fps=fps, events=ev), f, indent=1, default=float)
    else:
        pair(x.ref, x.ours, x.t0, x.t1, x.tol)
