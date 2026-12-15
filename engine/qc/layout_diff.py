"""layout_diff.py -- THE REFERENCE'S LAYOUT vs OURS, IN NUMBERS (look at full size, measure in numbers). Why: a copied split-screen hook once
had its title touching the split line (the reference keeps 19.5 px) and its speaker sat 14 % lower in the panel than the reference's speaker.

  layout_diff.py REF.mp4 OURS.mp4 --pair REF_T:OURS_T[:name] [--pair ...] [--tol 1.5] [--out DIR]
  layout_diff.py REF.mp4 OURS.mp4 --auto N [--out DIR]       (the middle of the first N shots of each video, paired in order)

For each pair of moments (the same shot of the hook in the reference and in ours):
1. ANCHORS: the frame edges and the PANEL SEAMS: a row where the picture above and below differ strongly and evenly across the width
   (a split layout's line), found from the row-to-row difference.
2. FACES: engine/face (MediaPipe) in each panel: face top, chin and height as a share of the PANEL (so a split layout compares panel to panel).
3. TEXT: Apple Vision OCR (visionscan), each line tightened to its glyph pixels (the dominant ink colour inside the OCR box); its box in px
   at 1080 wide, its distance to the nearest seam / frame edge, its width and height.
4. MATCHING: ours to the reference by role (the TITLE = the tallest text line; the other lines by the nearest centre), faces by panel.
5. THE TABLE: every measure side by side, the difference in px at 1080 wide (or in % of the panel for faces) and PASS / FAIL with the
   tolerance --tol (% of the frame height for positions and sizes, default 1.5 % = 29 px at 1920; faces: 4 % of the panel).
   A picture per pair (reference | ours) with the boxes and the seams drawn.
Exit 1 when a measure FAILS. Python: the Editing Engine Python (numpy, opencv, mediapipe). Licences: OpenCV Apache-2.0, MediaPipe Apache-2.0, Apple Vision
(macOS system framework) on a Mac, RapidOCR on Windows (engine/ocr/visionscan.py).
Run: ee layoutdiff REF.mp4 OURS.mp4 --pair REF_T:OURS_T [--out DIR]
"""
import argparse, json, os, subprocess, sys, tempfile
import numpy as np, cv2
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import paths  # noqa: E402,F401  (ffmpeg on the PATH)
OCR_PY = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ocr", "visionscan.py")   # Apple Vision on a Mac, RapidOCR elsewhere

sys.path.insert(0, os.path.join(os.path.dirname(HERE), "face")); import facelib   # engine/face

def probe(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate:format=duration", "-of", "json", p], capture_output=True, text=True)
    j = json.loads(r.stdout); s = j["streams"][0]; n, d = s["r_frame_rate"].split("/"); return s["width"], s["height"], float(n) / float(d), float(j["format"]["duration"])
def frame(p, t, w, h):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", p, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(h, w, 3).copy()
def seams(img):
    """horizontal seams of a split layout: rows where the picture above and below differ across most of the width."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(float); H = g.shape[0]
    # a seam = two picture REGIONS meet across the whole width: the band 4-12 px above vs the band 4-12 px below differs in 92 %+ of the
    # columns (a thin line, a row of converging lines or a card edge that does not span the width is not a seam)
    cs = np.cumsum(np.vstack([np.zeros((1, g.shape[1])), g]), 0); band = lambda a, b: (cs[b] - cs[a]) / (b - a)
    frac = np.zeros(H)
    for y in range(12, H - 12): frac[y] = (np.abs(band(y - 12, y - 4) - band(y + 4, y + 12)) > 25).mean()
    out = []
    for y in range(int(H * 0.12), int(H * 0.88)):
        if frac[y] > 0.92 and frac[y] == frac[max(0, y - 6):y + 7].max(): out.append(y)
    merged = []
    for y in out:
        if not merged or y - merged[-1] > 20: merged.append(y)
    return merged
def ocr(img):
    t = tempfile.mkdtemp(prefix="lay_"); f = os.path.join(t, "f.png"); cv2.imwrite(f, img)
    o = subprocess.run([sys.executable, OCR_PY, "--no-faces", f], capture_output=True, text=True).stdout.strip().splitlines()
    return json.loads(o[0])["text"] if o else []
def tighten(img, box):
    """the glyph box: the dominant ink colour inside the OCR box (far from the border median), then the pixels close to it."""
    H, W = img.shape[:2]; x0, y0, x1, y1 = box; px, py = int((x1 - x0) * .06), int((y1 - y0) * .15)
    x0, y0, x1, y1 = max(0, x0 - px), max(0, y0 - py), min(W, x1 + px), min(H, y1 + py)
    c = img[y0:y1, x0:x1].astype(int); border = np.concatenate([c[0], c[-1], c[:, 0], c[:, -1]]); med = np.median(border, 0)
    far = np.linalg.norm(c - med, axis=2) > 70
    if far.sum() < 30: return box
    q = (c[far] // 24); vals, cnt = np.unique(q, axis=0, return_counts=True); ink = vals[np.argmax(cnt)] * 24 + 12
    m = np.linalg.norm(c - ink, axis=2) < 60
    ys, xs = np.where(m)
    if len(ys) < 30: return box
    lo, hi = np.percentile(ys, [1, 99.5]); lx, hx = np.percentile(xs, [0.5, 99.5])
    gx0, gx1 = int(x0 + lx), int(x0 + hx); r0, r1 = int(y0 + lo), int(y0 + hi) + 1
    band = np.linalg.norm(img[r0:r1].astype(int) - ink, axis=2) < 60; col = band.sum(0) >= 3; gap = int(0.3 * (r1 - r0))
    for step, edge in ((-1, gx0), (1, gx1)):   # grow along the same ink colour past the OCR box (OCR can miss a letter over a bright picture)
        x, miss = edge, 0
        while 0 < x < W - 1 and miss <= gap:
            x += step; miss = 0 if col[x] else miss + 1
            if col[x]: edge = x
        if step < 0: gx0 = edge
        else: gx1 = edge
    return [gx0, r0, gx1, r1]
def measure(video, t):
    W, H, fps, dur = probe(video); img = frame(video, t, W, H); sc = 1080 / W
    S = seams(img); edges = [0] + S + [H]; panels = [(edges[i], edges[i + 1]) for i in range(len(edges) - 1) if edges[i + 1] - edges[i] > 0.2 * H]
    faces = []
    for pi, (a, b) in enumerate(panels):
        sub = img[a:b]; d = facelib.detector("mediapipe", W, b - a, image_mode=True).detect(sub)
        if d:
            f = max(d, key=lambda r: r["h"]); ph = b - a
            faces.append(dict(index=pi, panel=[a, b], top=f["top"][1] / ph * 100, chin=f["chin"][1] / ph * 100, h=f["h"] / ph * 100, cx=f["cx"] / W * 100))
    texts = []
    lines = ocr(img)
    merged = []   # OCR can split one big word (a bright picture behind a letter): join boxes on one line that touch (gap < 0.3 x height)
    for x in sorted(lines, key=lambda r: (round(r["box"][1] / 40), r["box"][0])):
        if merged and abs(merged[-1]["box"][1] - x["box"][1]) < 0.3 * (x["box"][3] - x["box"][1]) and 0 <= x["box"][0] - merged[-1]["box"][2] < 0.3 * (x["box"][3] - x["box"][1]):
            m0 = merged[-1]; m0["box"] = [m0["box"][0], min(m0["box"][1], x["box"][1]), x["box"][2], max(m0["box"][3], x["box"][3])]; m0["s"] += x["s"]
        else: merged.append(dict(s=x["s"], box=list(x["box"])))
    for x in merged:
        bx = x["box"]
        if bx[3] - bx[1] < 0.012 * H: continue
        tb = tighten(img, bx); cy = (tb[1] + tb[3]) / 2
        below = [s for s in S if s >= cy]; near = (min(below) if below else H) - tb[3]   # the gap under the text to the seam below its centre (or the frame bottom); < 0 = it overlaps
        texts.append(dict(s=x["s"], box=[round(v * sc) for v in tb], w=round((tb[2] - tb[0]) * sc), h=round((tb[3] - tb[1]) * sc),
                          gap_below=round(near * sc, 1), cx=round((tb[0] + tb[2]) / 2 * sc), cy=round(cy * sc)))
    texts.sort(key=lambda r: -r["h"])
    if len(texts) > 12:   # a TEXT TEXTURE (code, a page): keep its 3 largest lines + the subtitle band (68-78 % of the height)
        texture = len(texts); texts = texts[:3] + [t for t in texts[3:] if 0.68 * 1920 <= t["cy"] <= 0.78 * 1920]
        texts[0]["texture_lines"] = texture
    return dict(video=video, t=t, w=W, h=H, scale=sc, seams=[round(s * sc) for s in S], faces=faces, texts=texts, img=img)
def draw(m, path_or_none=None):
    img = cv2.resize(m["img"], (1080, int(m["h"] * m["scale"]))).copy()
    for s in m["seams"]: cv2.line(img, (0, s), (1080, s), (0, 255, 255), 2)
    for t in m["texts"]: x0, y0, x1, y1 = t["box"]; cv2.rectangle(img, (x0, y0), (x1, y1), (0, 255, 0), 2)
    for f in m["faces"]:
        a, b = [int(v * m["scale"]) for v in f["panel"]]; ph = b - a
        for k, c in (("top", (255, 0, 255)), ("chin", (255, 128, 0))): y = int(a + f[k] / 100 * ph); cv2.line(img, (300, y), (780, y), c, 2)
    return img
def compare(R, O, tol):
    rows, fails = [], 0; HH = 1920 * tol / 100
    def row(name, a, b, unit, lim):
        nonlocal fails; ok = abs(a - b) <= lim; fails += (not ok)
        rows.append([name, f"{a:.1f}{unit}", f"{b:.1f}{unit}", f"{b - a:+.1f}", "PASS" if ok else "FAIL"])
    row("panel seams (count)", len(R["seams"]), len(O["seams"]), "", 0)
    for i, (sr, so) in enumerate(zip(R["seams"], O["seams"])): row(f"seam {i + 1} y (px @1080)", sr, so, "", HH)
    OF = {f["index"]: f for f in O["faces"]}
    for fr in R["faces"]:
        i = fr["index"]
        if i not in OF: rows.append([f"face in panel {i + 1}", "found", "NOT FOUND", "", "FAIL"]); fails += 1; continue
        fo = OF[i]
        for k, lab in (("top", "face top"), ("chin", "chin"), ("h", "face height")): row(f"panel {i + 1}: {lab} (% of the panel)", fr[k], fo[k], " %", 4.0)
    if R["texts"] and O["texts"]:
        a, b = R["texts"][0], O["texts"][0]
        rows.append([f"TITLE: '{a['s'][:18]}' / '{b['s'][:18]}'", "", "", "", ""])
        if len(a["s"].replace(" ", "")) != len(b["s"].replace(" ", "")):   # different words: compare the width per letter, not the total width
            a = dict(a, w=a["w"] / max(1, len(a["s"].replace(" ", "")))); b = dict(b, w=b["w"] / max(1, len(b["s"].replace(" ", ""))))
            rows.append(["  (different words: 'width' = width per letter)", "", "", "", ""])
        keys = [("cx", "centre x"), ("cy", "centre y"), ("w", "width"), ("h", "height"), ("gap_below", "gap to the seam / bottom under it")]
        if len(a["s"].replace(" ", "")) != len(b["s"].replace(" ", "")) and abs(a["cx"] - 540) > 60:   # different words, not centred: the aligned edge
            dl, dr = abs(a["box"][0] - b["box"][0]), abs(a["box"][2] - b["box"][2])
            if dl <= dr: a = dict(a, cx=a["box"][0]); b = dict(b, cx=b["box"][0]); keys[0] = ("cx", "left edge (aligned)")
            else: a = dict(a, cx=a["box"][2]); b = dict(b, cx=b["box"][2]); keys[0] = ("cx", "right edge (aligned)")
        for k, lab in keys:
            lim = max(HH, 0.06 * a["w"]) if k == "w" else max(10, 0.35 * abs(a[k])) if k == "gap_below" else HH   # a gap is small: its own tolerance
            row(f"  title {lab} (px @1080)", a[k], b[k], "", lim)
        used = set()
        for t in R["texts"][1:]:   # each of ours matches at most one; no partner within 12 % of the frame = not in ours (WARN: small print can be decoration)
            cand = [(abs(u["cx"] - t["cx"]) + abs(u["cy"] - t["cy"]), j, u) for j, u in enumerate(O["texts"][1:]) if j not in used]
            d, j, best = min(cand, key=lambda c: c[0]) if cand else (9e9, -1, None)
            if best is None or d > 0.12 * 1920: rows.append([f"text '{t['s'][:20]}'", f"y {t['cy']}, h {t['h']}", "not in ours", "", "WARN"]); continue
            used.add(j)
            if t["h"] < 0.03 * 1920:   # small print (notes, labels): decoration, a WARN, not a layout FAIL
                dy, dh = best["cy"] - t["cy"], best["h"] - t["h"]
                rows.append([f"small text '{t['s'][:14]}'/'{best['s'][:14]}' centre y / height", f"{t['cy']} / {t['h']}", f"{best['cy']} / {best['h']}", f"{dy:+} / {dh:+}", "ok" if abs(dy) <= HH and abs(dh) <= HH else "WARN"]); continue
            row(f"text '{t['s'][:14]}'/'{best['s'][:14]}' centre y", t["cy"], best["cy"], "", HH); row("  its height", t["h"], best["h"], "", HH)
        for j, u in enumerate(O["texts"][1:]):
            if j not in used: rows.append([f"text '{u['s'][:20]}'", "not in the reference", f"y {u['cy']}, h {u['h']}", "", "WARN"])
    elif R["texts"]: rows.append(["title", R["texts"][0]["s"][:20], "NO TEXT", "", "FAIL"]); fails += 1
    return rows, fails
def cuts(video, n):
    W, H, fps, dur = probe(video)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-t", "15", "-vf", "scale=64:114,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    F = np.frombuffer(raw, np.uint8).reshape(-1, 114, 64).astype(float); d = np.abs(np.diff(F, axis=0)).mean((1, 2))
    c = [0] + [i + 1 for i in range(len(d)) if d[i] > max(18, 4 * np.median(d))] + [len(F)]
    shots = [(c[i], c[i + 1]) for i in range(len(c) - 1) if c[i + 1] - c[i] >= 4][:n]
    return [((a + b) / 2) / fps for a, b in shots]

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("ref"); ap.add_argument("ours"); ap.add_argument("--pair", action="append", default=[])
    ap.add_argument("--auto", type=int, default=0); ap.add_argument("--map", help='JSON [{"ref_t", "ours_t", "name"}]: which of our shots copies which reference shot (from the plan)'); ap.add_argument("--tol", type=float, default=1.5); ap.add_argument("--out")
    a = ap.parse_args()
    pairs = [(float(p.split(":")[0]), float(p.split(":")[1]), p.split(":")[2] if p.count(":") > 1 else f"pair {i + 1}") for i, p in enumerate(a.pair)]
    if a.map: pairs += [(m["ref_t"], m["ours_t"], m["name"]) for m in json.load(open(a.map))]
    if a.auto:
        cr, co = cuts(a.ref, a.auto), cuts(a.ours, a.auto)
        print("WARNING: --auto pairs shots BY ORDER; when the two shot lists differ (a shot added or dropped) the later pairs compare different scenes. Prefer --map.")
        pairs += [(r, o, f"shot {i + 1}") for i, (r, o) in enumerate(zip(cr, co))]
    out = a.out or tempfile.mkdtemp(prefix="layout_"); os.makedirs(out, exist_ok=True); md, total = [], 0
    for rt, ot, name in pairs:
        R, O = measure(a.ref, rt), measure(a.ours, ot); rows, fails = compare(R, O, a.tol); total += fails
        md.append(f"## {name}: reference {rt:.2f} s vs ours {ot:.2f} s -- {'PASS' if not fails else f'{fails} FAIL'}\n\n| measure | reference | ours | difference | verdict |\n|---|---|---|---|---|\n"
                  + "\n".join("| " + " | ".join(map(str, r)) + " |" for r in rows) + "\n")
        pic = np.hstack([draw(R), cv2.resize(draw(O), (1080, int(O["h"] * O["scale"])))]) if R["h"] * R["scale"] == O["h"] * O["scale"] else draw(O)
        cv2.imwrite(os.path.join(out, f"{name.replace(' ', '_')}.jpg"), cv2.resize(pic, (pic.shape[1] // 2, pic.shape[0] // 2)))
        json.dump(dict(ref={k: v for k, v in R.items() if k != "img"}, ours={k: v for k, v in O.items() if k != "img"}), open(os.path.join(out, f"{name.replace(' ', '_')}.json"), "w"), indent=1)
    text = "\n".join(md); open(os.path.join(out, "layout.md"), "w").write(text); print(text); print("->", out); sys.exit(1 if total else 0)
