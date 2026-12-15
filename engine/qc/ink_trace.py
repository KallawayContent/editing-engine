"""ink_trace.py -- HOW EACH TEXT ELEMENT COMES IN AND GOES OUT, measured per frame (look at full size, measure in numbers).
Why: a copied hook once missed the reference title's on/off flicker, although the flicker was visible in a frame strip.

  trace:    ee ink trace VIDEO --at T [--window 1.0] [--box x,y,w,h ...] [--min-h 0.012] [--out OUT.json]
  compare:  ee ink compare REF.json OURS.json [--md OUT.md]
  both:     ee ink pair REF.mp4 REF_T OURS.mp4 OURS_T [--window 1.0] [--out DIR]    (trace both + compare; exit 1 when an entrance differs)

THE METHOD. At the settle time T the element is on screen and still:
1. The elements: the OCR (engine/ocr/visionscan.py) at T finds the text lines (or --box gives them). Each OCR box is tightened to its
   GLYPH pixels: the pixels whose colour differs from the box border's median by > 60 (Lab-free RGB distance) = the element's ink mask.
2. Per frame from T - window to T + window: ink(f) = the share of the mask's pixels whose colour is within 45 of their colour at T.
   1.0 = the element looks as it does at T; 0 = gone. The background behind the glyphs does not count (it is outside the mask).
3. The entrance (looking back from T): the first frame with ink > 0.1; "cut" = 0 -> 0.9+ in 1 frame; "fade" = frames to 50 % and 95 %;
   "flicker" = after it first reaches 0.6 it drops under 0.2 again (each drop = one blink); "type-on" = the ink's right edge moves right
   over 3+ frames (a write-on / typewriter). The exit (looking forward): the last frame over 0.5, and how (cut / fade / flicker).
4. compare: the elements are matched by their place on the frame (centre, normalised 0-1), then by size. A difference in the entrance TYPE,
   the blink count, or more than 2 frames (at the reference's rate, in seconds) in the time to 95 % = DIFFERENT.
Times in seconds AND frames at the file's real rate. Python: the Editing Engine Python (numpy, opencv). Licences: numpy BSD, OpenCV Apache-2.0,
Apple Vision on a Mac, RapidOCR on Windows (engine/ocr/visionscan.py).
"""
import argparse, json, os, subprocess, sys, tempfile
import numpy as np, cv2
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import paths  # noqa: E402,F401  (ffmpeg on the PATH)
OCR_PY = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ocr", "visionscan.py")   # Apple Vision on a Mac, RapidOCR elsewhere


def probe(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate", "-of", "json", p], capture_output=True, text=True)
    s = json.loads(r.stdout)["streams"][0]; n, d = s["r_frame_rate"].split("/"); return s["width"], s["height"], float(n) / float(d)
def frames(p, f0, f1, w, h):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-vf", f"select='between(n\\,{f0}\\,{f1})'", "-vsync", "0", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)
def ocr(img):
    t = tempfile.mkdtemp(prefix="ink_"); f = os.path.join(t, "f.png"); cv2.imwrite(f, img)
    out = subprocess.run([sys.executable, OCR_PY, "--no-faces", f], capture_output=True, text=True).stdout.strip().splitlines()
    return json.loads(out[0])["text"] if out else []

def glyph_mask(img, box, pad=0.08):
    """the element's ink: pixels in the (padded) box whose colour differs from the box border's median."""
    H, W = img.shape[:2]; x0, y0, x1, y1 = box; px, py = int((x1 - x0) * pad), int((y1 - y0) * pad)
    x0, y0, x1, y1 = max(0, x0 - px), max(0, y0 - py), min(W, x1 + px), min(H, y1 + py)
    c = img[y0:y1, x0:x1].astype(int); border = np.concatenate([c[0], c[-1], c[:, 0], c[:, -1]])
    med = np.median(border, axis=0); m = np.linalg.norm(c - med, axis=2) > 60
    if m.sum() < 30: return None
    ys, xs = np.where(m)
    return dict(box=[int(x0 + xs.min()), int(y0 + ys.min()), int(x0 + xs.max() + 1), int(y0 + ys.max() + 1)], region=[x0, y0, x1, y1], mask=m)

def trace_one(F, ref_idx, el):
    x0, y0, x1, y1 = el["region"]; m = el["mask"]; R = F[ref_idx][y0:y1, x0:x1].astype(int)[m]
    ink, right, top = [], [], []
    ys_of_mask, xs_of_mask = np.where(m)
    G = R.mean(0)          # the glyph's settled mean colour (BGR)
    cc = F[ref_idx][y0:y1, x0:x1].astype(int); BG = np.median(np.concatenate([cc[0], cc[-1], cc[:, 0], cc[:, -1]]), 0)   # the background around it
    for f in F:
        c = f[y0:y1, x0:x1].astype(int)[m]; ok = np.linalg.norm(c - R, axis=1) < 45
        ink.append(float(ok.mean())); right.append(float(np.percentile(xs_of_mask[ok], 98)) if ok.sum() > 20 else -1.0)
        # the TOP edge of the glyph-bright rows in the region (a rise = it moves up)
        reg = np.linalg.norm(f[y0:y1, x0:x1].astype(int) - BG, axis=2) > 60   # pixels that stand out from the background (a dim, rising word counts too)
        rows = np.where(reg.sum(1) > max(3, 0.02 * reg.shape[1]))[0]
        top.append(float(rows.min()) if len(rows) else -1.0)
    return np.array(ink), np.array(right), np.array(top)

def describe(ink, right, ref_idx, fps, f_first, top=None, hgt=1):
    """the entrance (before ref_idx) and the exit (after) of one ink curve."""
    pre = ink[:ref_idx + 1]; out = {}
    start = next((i for i in range(len(pre)) if pre[i] > 0.1 and all(pre[i:min(i + 2, len(pre))] > 0.1)), 0)
    # walk back from the settle frame to the last frame under 0.1 = the last (re)entrance; blinks = drops under 0.2 after a 0.6+
    blinks, seen_hi = 0, False
    for v in pre[start:]:
        if v >= 0.6: seen_hi = True
        elif v < 0.2 and seen_hi: blinks += 1; seen_hi = False
    first95 = next((i for i in range(start, len(pre)) if pre[i] >= 0.95), ref_idx)
    first50 = next((i for i in range(start, len(pre)) if pre[i] >= 0.5), ref_idx)
    r = right[start:first95 + 1]; r = r[r >= 0]
    typeon = len(r) >= 4 and (r[-1] - r[0]) > 0.3 * (np.max(right) - np.min(right[right >= 0]) + 1) and np.all(np.diff(r) >= -2)
    # a RISE (a mask reveal from below): the ink's top edge moves UP by 25 %+ of the element's height during the entrance
    if top is not None:      # from the first frame any glyph-coloured row shows (a moving word shows before its ink lines up)
        lit = [i for i in range(first95 + 1) if top[i] >= 0]; s0 = lit[0] if lit else start
        for i in range(first95, -1, -1):
            if top[i] < 0: s0 = i + 1; break
        tp = top[s0:first95 + 1]
    else: tp = np.array([])
    rise = len(tp) >= 3 and (tp[0] - tp[-1]) > 0.25 * hgt
    drop = len(tp) >= 3 and (tp[-1] - tp[0]) > 0.25 * hgt
    if blinks: kind = "flicker"
    elif typeon: kind = "type-on"
    elif rise: kind = "rise (mask reveal from below)"
    elif drop: kind = "drop (from above)"
    elif first95 - start <= 1: kind = "cut"
    else: kind = "fade"
    present_at_window_start = pre[0] > 0.5
    if present_at_window_start and not blinks: kind = "cut (at the first frame)" if f_first == 0 else "already on"
    out["entrance"] = dict(kind=kind, first_frame=int(f_first + start), first_s=round((f_first + start) / fps, 3),
                           frames_to_50=int(first50 - start), frames_to_95=int(first95 - start), s_to_95=round((first95 - start) / fps, 3), blinks=int(blinks))
    post = ink[ref_idx:]; last = next((i for i in range(len(post) - 1, -1, -1) if post[i] > 0.5), 0)
    gone = last + 1 < len(post)
    if gone:
        tail = post[last + 1:last + 6]; ek = "cut" if (len(tail) and tail[0] < 0.1) else "fade"
        out["exit"] = dict(kind=ek, last_frame=int(f_first + ref_idx + last), last_s=round((f_first + ref_idx + last) / fps, 3))
    else: out["exit"] = dict(kind="still on at the window end")
    return out

def trace(video, t, window=1.0, boxes=None, min_h=0.012):
    W, H, fps = probe(video); fr = int(round(t * fps)); f0 = max(0, fr - int(window * fps)); f1 = fr + int(window * fps)
    F = frames(video, f0, f1, W, H); ref_idx = fr - f0
    if ref_idx >= len(F): ref_idx = len(F) - 1
    if boxes: cands = [dict(s=f"box{i}", box=[b[0], b[1], b[0] + b[2], b[1] + b[3]]) for i, b in enumerate(boxes)]
    else: cands = [dict(s=x["s"], box=x["box"]) for x in ocr(F[ref_idx]) if (x["box"][3] - x["box"][1]) >= min_h * H]
    els = []
    for c in cands:
        g = glyph_mask(F[ref_idx], c["box"])
        if not g: continue
        ink, right, top = trace_one(F, ref_idx, g); d = describe(ink, right, ref_idx, fps, f0, top, g["box"][3] - g["box"][1])
        bx = g["box"]
        els.append(dict(text=c["s"], box=bx, box_norm=[round(bx[0] / W, 4), round(bx[1] / H, 4), round(bx[2] / W, 4), round(bx[3] / H, 4)],
                        ink=[round(float(v), 3) for v in ink], **d))
    return dict(video=video, t=t, fps=fps, w=W, h=H, window=[f0, f1], elements=els)

def match(A, B):
    pairs, used = [], set()
    for a in A["elements"]:
        ca = np.array([(a["box_norm"][0] + a["box_norm"][2]) / 2, (a["box_norm"][1] + a["box_norm"][3]) / 2]); ha = a["box_norm"][3] - a["box_norm"][1]
        best, bd = None, 9
        for j, b in enumerate(B["elements"]):
            if j in used: continue
            cb = np.array([(b["box_norm"][0] + b["box_norm"][2]) / 2, (b["box_norm"][1] + b["box_norm"][3]) / 2]); hb = b["box_norm"][3] - b["box_norm"][1]
            d = np.linalg.norm(ca - cb) + 0.5 * abs(np.log((ha + 1e-4) / (hb + 1e-4)))
            if d < bd: best, bd = j, d
        if best is not None and bd < 0.45: used.add(best); pairs.append((a, B["elements"][best]))
        else: pairs.append((a, None))
    return pairs

def compare(A, B):
    rows, bad = [], 0
    for a, b in match(A, B):
        ea = a["entrance"]
        if b is None: rows.append([a["text"][:28], f"{ea['kind']} ({ea['blinks']} blinks, 95 % in {ea['s_to_95']} s)", "-- not found --", "MISSING"]); bad += 1; continue
        eb = b["entrance"]
        same = ea["kind"] == eb["kind"] and ea["blinks"] == eb["blinks"] and abs(ea["s_to_95"] - eb["s_to_95"]) <= 2 / A["fps"] + 1e-6
        if not same: bad += 1
        rows.append([f"{a['text'][:22]} / {b['text'][:22]}", f"{ea['kind']}, {ea['blinks']} blinks, 95 % in {ea['s_to_95']} s", f"{eb['kind']}, {eb['blinks']} blinks, 95 % in {eb['s_to_95']} s", "same" if same else "DIFFERENT"])
    md = "| element (ref / ours) | reference entrance | our entrance | verdict |\n|---|---|---|---|\n" + "\n".join("| " + " | ".join(r) + " |" for r in rows)
    return md, bad

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    t = sp.add_parser("trace"); t.add_argument("video"); t.add_argument("--at", type=float, required=True); t.add_argument("--window", type=float, default=1.0)
    t.add_argument("--box", action="append", default=[]); t.add_argument("--min-h", type=float, default=0.012); t.add_argument("--out")
    c = sp.add_parser("compare"); c.add_argument("ref"); c.add_argument("ours"); c.add_argument("--md")
    p = sp.add_parser("pair"); p.add_argument("ref"); p.add_argument("ref_t", type=float); p.add_argument("ours"); p.add_argument("ours_t", type=float)
    p.add_argument("--window", type=float, default=1.0); p.add_argument("--box-ref", action="append", default=[]); p.add_argument("--box-ours", action="append", default=[]); p.add_argument("--out")
    a = ap.parse_args()
    bx = lambda L: [list(map(int, b.split(","))) for b in L] or None
    if a.cmd == "trace":
        r = trace(a.video, a.at, a.window, bx(a.box), a.min_h); s = json.dumps(r, indent=1)
        open(a.out, "w").write(s) if a.out else None
        for e in r["elements"]: print(f"{e['text'][:30]:30s} box {e['box']}  in: {e['entrance']}  out: {e['exit']}")
    elif a.cmd == "compare":
        md, bad = compare(json.load(open(a.ref)), json.load(open(a.ours))); print(md); open(a.md, "w").write(md) if a.md else None; sys.exit(1 if bad else 0)
    else:
        R = trace(a.ref, a.ref_t, a.window, bx(a.box_ref)); O = trace(a.ours, a.ours_t, a.window, bx(a.box_ours))
        md, bad = compare(R, O)
        if a.out:
            os.makedirs(a.out, exist_ok=True); json.dump(R, open(os.path.join(a.out, "ref.json"), "w"), indent=1); json.dump(O, open(os.path.join(a.out, "ours.json"), "w"), indent=1)
            open(os.path.join(a.out, "ink.md"), "w").write(md)
        print(md); sys.exit(1 if bad else 0)
