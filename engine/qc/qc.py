"""qc.py RENDER.mp4 [options] -- THE QC OF A RENDERED VIDEO before anyone sees it (engine/qc).

It reads ONLY the rendered file (the engine's plan format is not fixed). Optional inputs make it stronger:
  --boxes BOXES.json      element boxes per frame, when the renderer writes them (see "BOXES" below)
  --expect-sounds S.json  the planned sounds (engine/qc/sounds.py has the format)
  --target-lufs N         the loudness target (default -14), --lufs-tol (default 1.5), --max-tp (default -1.0 dBTP)
  --platform both|instagram|tiktok   the app UI to keep the text clear of (default both)
  --every N               sample every Nth frame (default: fps / 3, so 3 frames a second) + every cut frame + the first and last
  --out DIR               the report folder (default: <render folder>/<render name>.qc/)
  --faces auto|vision|F   the face source (default auto = engine/face if present)
  --matte-check C.json    the check.json of engine/matte/sam2_matte.py for a cut-out in this render (+ --matte-offset FRAMES)
  --keep-frames           keep the sampled PNG frames in DIR/frames/
Output: DIR/qc.json, DIR/qc.md, DIR/crops/*.png (one picture per finding). Exit 1 when a FAIL is found, 0 otherwise, 2 on a usage error.

THE CHECKS (technical checks only; no style rules):
 frame_edge     text closer than 100 px to the left / right edge (both apps crop ~97 px off each side on a tall phone)
 safe_zone      text under the Instagram / TikTok UI (zones.py: measured boxes)
 text_touch     two text lines whose boxes overlap
 subtitle_crowd another text within a few px of the subtitle line (the most used text band)
 low_contrast   a text line with a WCAG contrast under 2:1 at its glyph edges AND a colour difference (CIEDE2000) under 15
 washout        part of a line (2+ of its slices) under 1.5:1 while the line as a whole passes
 text_on_face   a text box over the eyes-to-mouth part of the face (text_on_chin = only the chin / forehead: a WARN)
 picture_on_face  a straight picture edge across the face, or the face gone while the person's body and room stay
 flash          a stray frame: one or two frames that differ from both neighbours while the neighbours match
 split_change   two parts of the frame change 1-3 frames apart, with no motion around them (not "on one frame")
 text_linger / text_early   a text of the old shot still on the first 1-2 frames of the new shot, or 1 frame early (OCR at each cut)
 black / freeze black frames inside the video; a frozen picture for 2 s or more (a hung render)
 loudness / true_peak / silence / sound   the delivered audio
 matte_leak     the flags of engine/matte/sam2_matte.py's check.json (--matte-check)
A text finding seen on one sampled frame is looked for again 1 and 2 frames before and after (the confirmation pass). Seen on 2+ frames
= a FAIL; seen once = a WARN (an animation in transit). A contrast finding whose text reads well (2:1+) within 0.5 s = a fade: a WARN.
THE FACE: engine/face/face_track.py (MediaPipe) when it is there (--faces auto), else the faces of the OCR scan; --faces vision | FACES.json.

BOXES.json (optional): {"fps": 30, "elements": [{"id": "sub-12", "kind": "text|subtitle|title|image|video|card", "from": 12, "to": 40,
  "box": [x0, y0, x1, y1], "boxes": {"14": [x0, y0, x1, y1], ...}, "allow_face": false}]}. "box" holds for every frame from..to (inclusive)
  unless "boxes" names that frame. Text kinds get frame_edge / safe_zone / text_touch on every frame; image kinds get picture_on_face
  on the sampled frames (the face from Vision), unless "allow_face" (a centred "look at this" picture may cover the face on purpose).

Tools: ffmpeg/ffprobe (LGPL/GPL build; called as programs), engine/ocr/visionscan.py (Apple Vision, a macOS system framework, on a Mac;
RapidOCR + YuNet on Windows), numpy + scipy + opencv-python + scikit-image (BSD / Apache-2.0). All free; commercial use allowed.
Run: ee qc RENDER.mp4 [options]
"""
import argparse, json, os, re, shutil, subprocess, sys, time
from collections import defaultdict

import cv2
import numpy as np
from skimage.color import deltaE_ciede2000, rgb2lab

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import zones as Z          # noqa: E402
import faces as FACES      # noqa: E402
import sounds as SND       # noqa: E402

ENGINE = os.path.dirname(HERE)
sys.path.insert(0, ENGINE); import paths as _engine_paths  # noqa: E402,F401  (ffmpeg on the PATH)
OCR_PY = os.path.join(ENGINE, "ocr", "visionscan.py")   # Apple Vision on a Mac, RapidOCR + YuNet on Windows

# ---- thresholds (tuned on real test renders) ----
MIN_TEXT_H = 0.012        # text lines shorter than 1.2 % of the frame height (23 px at 1920) = small print inside a picture: not checked
MIN_CONF = 0.5            # Vision confidence
CONTRAST_FAIL, CONTRAST_WARN, DE_FAIL = 1.5, 2.0, 15.0   # under 1.5:1 = washed out (FAIL); 1.5-2:1 = weak (WARN)
SLICE_FAIL = 1.5
TOUCH_FRAC = 0.20         # two lines overlap by 20 % of the smaller line's height (and overlap in x) = touching
CROWD_PX = 0.25           # another text within 0.25 x the subtitle height of a subtitle word = crowding
FACE_TEXT_FRAC = 0.25     # the text box has 25 % of itself inside the face core, or covers 5 % of the face core
FLASH_CELL, FLASH_SAME = 28.0, 9.0
SPLIT_CELL, SPLIT_MIN_CELLS, SPLIT_QUIET, SPLIT_STILL = 30.0, 3, 1, 8.0
EDGE_GOOD = 0.35          # an outline / shadow with 3:1 on 35 % of the glyph edge: low contrast is only a WARN
DECOR_RATIO, DECOR_DE, DECOR_H = 1.35, 8.0, 0.10   # big (> 10 % of the height) type at < 1.35:1 = a decorative texture, not checked
CONFIRM_STEP = 2          # a finding seen on one sampled frame is looked for again 2 frames before and after
EDGE_SLACK = 0.007        # a text up to 0.7 % of the width (8 px) into the side band = WARN (frame_edge_near), more = frame_edge


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, **kw)


def probe(path):
    r = run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate,nb_frames:format=duration",
             "-of", "json", path], text=True)
    d = json.loads(r.stdout or "{}")
    v = next((s for s in d.get("streams", []) if s["codec_type"] == "video"), None)
    if not v:
        raise SystemExit("no video stream in " + path)
    a, b = v["r_frame_rate"].split("/")
    fps = float(a) / float(b)
    dur = float(d["format"]["duration"])
    return {"w": int(v["width"]), "h": int(v["height"]), "fps": fps, "duration": dur,
            "nb_frames": int(v.get("nb_frames") or round(dur * fps)),
            "audio": any(s["codec_type"] == "audio" for s in d.get("streams", []))}


# ---------------------------------------------------------------- the small frames: cuts, flashes, split changes
def signatures(path, w, h):
    sw = 72
    sh = int(round(sw * h / w / 2)) * 2
    raw = run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={sw}:{sh}:flags=area,format=rgb24", "-fps_mode", "passthrough",
               "-f", "rawvideo", "-"]).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, sh, sw, 3)


def cell_diffs(S, a, b, cell=12):
    """mean abs difference of frames a and b per cell (cell x cell px of the small frame)"""
    d = np.abs(S[a].astype(np.int16) - S[b].astype(np.int16)).mean(2).astype(np.float32)
    gh, gw = d.shape[0] // cell, d.shape[1] // cell
    return d[:gh * cell, :gw * cell].reshape(gh, cell, gw, cell).mean((1, 3))


def motion_events(S, fps):
    n = len(S)
    whole = np.zeros(n, np.float32)
    strong = np.zeros(n, np.int32)
    cells = [None] * n
    for i in range(1, n):
        c = cell_diffs(S, i, i - 1)
        cells[i] = c
        whole[i] = c.mean()
        strong[i] = int((c > SPLIT_CELL).sum())
    ncell = cells[1].size if n > 1 else 1
    # change frames (for sampling): a big part of the frame changes on this frame
    changes = [i for i in range(1, n) if strong[i] >= max(3, 0.12 * ncell)]
    # FLASH: frame i (or i, i+1) differs from both neighbours, and the neighbours match each other, in 2+ cells
    flashes = []
    for i in range(1, n - 1):
        A, B, C = cells[i], cell_diffs(S, i, i + 1), cell_diffs(S, i - 1, i + 1)
        m = (A > FLASH_CELL) & (B > FLASH_CELL) & (C < FLASH_SAME)
        if m.sum() >= 2:
            flashes.append({"frame": i, "len": 1, "cells": int(m.sum()), "mask": m})
    for i in range(1, n - 2):
        A, B, C, D = cells[i], cell_diffs(S, i + 1, i + 2), cell_diffs(S, i - 1, i + 2), cell_diffs(S, i, i + 1)
        m = (A > FLASH_CELL) & (B > FLASH_CELL) & (C < FLASH_SAME) & (D < FLASH_SAME)
        if m.sum() >= 2 and not any(f["frame"] in (i, i + 1) for f in flashes):
            flashes.append({"frame": i, "len": 2, "cells": int(m.sum()), "mask": m})
    # SPLIT CHANGE: two changes 1-3 frames apart where some cells change ONLY on the first and others ONLY on the second (a part of the
    # old shot that stays after the cut, or a part that changes before it), with no motion between them and right after the second
    ev = [i for i in range(1, n) if strong[i] >= 1]
    splits = []
    for a in ev:
        if strong[a] < SPLIT_MIN_CELLS:
            continue
        for b in ev:
            if not 1 <= b - a <= 3:
                continue
            ma, mb = cells[a] > SPLIT_CELL, cells[b] > SPLIT_CELL
            only_a = ma & (cells[b] < SPLIT_STILL)
            only_b = mb & (cells[a] < SPLIT_STILL)
            quiet = all(strong[k] <= SPLIT_QUIET for k in list(range(a + 1, b)) + [b + 1] if 0 < k < n)
            if only_a.sum() >= SPLIT_MIN_CELLS and only_b.sum() >= 1 and quiet:
                splits.append({"a": a, "b": b, "ma": only_a, "mb": only_b})
    return {"whole": whole, "strong": strong, "changes": changes, "flashes": flashes, "splits": splits, "ncell": ncell}


# ---------------------------------------------------------------- full frames + Vision
def extract(path, frames, outdir):
    os.makedirs(outdir, exist_ok=True)
    frames = sorted(set(frames))
    paths = {}
    for k in range(0, len(frames), 150):                      # chunks keep the select expression short
        chunk = frames[k:k + 150]
        expr = "+".join(f"eq(n\\,{f})" for f in chunk)
        tmp = os.path.join(outdir, f"_chunk{k:05d}_%04d.png")
        run(["ffmpeg", "-v", "error", "-y", "-i", path, "-vf", f"select='{expr}'", "-fps_mode", "passthrough", tmp])
        got = sorted(x for x in os.listdir(outdir) if x.startswith(f"_chunk{k:05d}_"))
        for f, name in zip(chunk, got):
            dst = os.path.join(outdir, f"f{f:06d}.png")
            os.replace(os.path.join(outdir, name), dst)
            paths[f] = dst
    return paths


def vision(paths, outdir):
    lst = os.path.join(outdir, "_vision_list.txt")
    order = sorted(paths)
    with open(lst, "w", encoding="utf-8") as fh:
        fh.write("\n".join(paths[f] for f in order))
    r = run([sys.executable, OCR_PY, "--list", lst], text=True)
    out = {}
    for f, line in zip(order, r.stdout.strip().split("\n")):
        out[f] = json.loads(line)
    return out


# ---------------------------------------------------------------- contrast at the glyph edge
def lin(c):
    c = c / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def rel_lum(rgb):
    l = lin(rgb.astype(np.float32))
    return 0.2126 * l[..., 0] + 0.7152 * l[..., 1] + 0.0722 * l[..., 2]


def ratio(a, b):
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def text_contrast(img, box):
    """WCAG contrast of a text line against the pixels right around its glyphs. img = RGB uint8."""
    H, W = img.shape[:2]
    x0, y0, x1, y1 = [int(v) for v in box]
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
    h = y1 - y0
    if h < 6 or x1 - x0 < 6:
        return None
    pad = max(4, int(0.15 * h))                                  # small: a label box (pill) around the text stays the background
    X0, Y0, X1, Y1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad)
    big = img[Y0:Y1, X0:X1]
    L = rel_lum(big)
    inner = np.zeros(L.shape, bool)
    inner[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0] = True
    # THE GLYPHS: the text colour is the brightest or the darkest uniform colour in the box. For each of the two, the mask = the pixels
    # near that extreme; the right one fills a good part of the box and little of the pad around it (the background runs on outside).
    v = np.sqrt(L)                                               # about perceptual
    vin, ring = v[inner], ~inner
    hiv, lov = float(np.percentile(vin, 97)), float(np.percentile(vin, 3))
    best = None
    per = np.zeros(L.shape, bool)                                # the box's own 2 px border: the background touches it all round,
    iy0, iy1, ix0, ix1 = y0 - Y0, y1 - Y0, x0 - X0, x1 - X0       # the glyphs only here and there
    per[iy0:iy0 + 2, ix0:ix1] = per[iy1 - 2:iy1, ix0:ix1] = per[iy0:iy1, ix0:ix0 + 2] = per[iy0:iy1, ix1 - 2:ix1] = True
    rng = max(0.04, hiv - lov)
    for G in [v >= hiv - k * rng for k in (0.06, 0.12, 0.25)] + [v <= lov + k * rng for k in (0.06, 0.12, 0.25)]:
        fi = float(G[inner].mean())
        fr = float(G[ring].mean()) if ring.any() else 0.0
        if not 0.04 <= fi <= 0.8:
            continue
        fb_ = float(G[per].mean())
        score = fi / (fr + 0.02) * (1 - fb_) ** 2
        if best is None or score > best[0]:
            best = (score, G & inner)
    if best is None:
        return None
    G = best[1]
    if G.sum() < 20:
        return None
    k3 = np.ones((3, 3), np.uint8)
    core = cv2.erode(G.astype(np.uint8), k3).astype(bool)
    if core.sum() < 0.3 * G.sum():
        core = G
    r = max(2, h // 10)
    near = cv2.dilate(G.astype(np.uint8), k3).astype(bool)
    halo = cv2.dilate(G.astype(np.uint8), np.ones((2 * r + 1, 2 * r + 1), np.uint8)).astype(bool) & ~near
    e = max(2, h // 25)
    edge = cv2.dilate(G.astype(np.uint8), np.ones((2 * e + 1, 2 * e + 1), np.uint8)).astype(bool) & ~near & ~G

    def measure(cm, hm):
        if cm.sum() < 12 or hm.sum() < 12:
            return None
        lt = float(np.median(L[cm]))
        lh = L[hm]
        lighter = lt > float(np.median(lh))
        lb = float(np.percentile(lh, 80 if lighter else 20))   # the worst part of the background next to the glyphs
        trgb = np.median(big[cm], 0)
        sel = lh >= lb if lighter else lh <= lb
        brgb = np.median(big[hm][sel], 0) if sel.any() else np.median(big[hm], 0)
        de = float(deltaE_ciede2000(rgb2lab(trgb[None, None] / 255.0), rgb2lab(brgb[None, None] / 255.0))[0, 0])
        return {"ratio": round(ratio(lt, lb), 2), "dE": round(de, 1), "text_rgb": [int(c) for c in trgb], "bg_rgb": [int(c) for c in brgb]}

    whole = measure(core, halo)
    if not whole:
        return None
    # AN OUTLINE OR SHADOW: the share of the thin ring right at the glyphs that has 3:1 or more against the text
    lt = float(np.median(L[core]))
    le = L[edge]
    whole["edge_good"] = round(float(((np.maximum(lt, le) + 0.05) / (np.minimum(lt, le) + 0.05) >= 3.0).mean()) if len(le) else 0.0, 2)
    ns = int(np.clip(round((x1 - x0) / (0.6 * h)), 4, 14))
    edges = np.linspace(x0 - X0, x1 - X0, ns + 1).astype(int)
    sl = []
    for a, b in zip(edges[:-1], edges[1:]):
        cols = np.zeros(L.shape, bool)
        cols[:, a:b] = True
        m = measure(core & cols, halo & cols)
        sl.append(m["ratio"] if m else None)
    whole["slices"] = sl
    return whole


# ---------------------------------------------------------------- geometry helpers
def inter(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])), max(0, min(a[3], b[3]) - max(a[1], b[1]))


def area(b):
    return max(0, b[2] - b[0]) * max(0, b[3] - b[1])


def norm_text(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def usable_texts(res, H):
    out = []
    for t in res.get("text", []):
        b = t["box"]
        hgt = b[3] - b[1]
        s = norm_text(t["s"])
        if t["conf"] < MIN_CONF or hgt < MIN_TEXT_H * H or not s:
            continue
        if len(s.replace(" ", "")) < 2 and hgt < 0.03 * H:
            continue
        out.append(t)
    return out


def faces_of(res, W, H):
    return [f["box"] for f in res.get("faces", []) if f["conf"] >= 0.5 and area(f["box"]) >= 0.004 * W * H]


FACE_TRIM_BOTTOM = 0.15   # Vision's box runs below the chin; engine/face's box ends at the chin (main() sets 0.0 then)


def face_core(fb):
    """the face without its edges: 8 % in from each side, and (Vision only) 15 % up from the bottom"""
    x0, y0, x1, y1 = fb
    w, h = x1 - x0, y1 - y0
    return [x0 + 0.08 * w, y0, x1 - 0.08 * w, y1 - FACE_TRIM_BOTTOM * h]


def face_key(fb):
    """the eyes-to-mouth part of the face: text there hides what a viewer looks at (the chin and the forehead matter less)"""
    x0, y0, x1, y1 = fb
    w, h = x1 - x0, y1 - y0
    bottom = 0.86 if FACE_TRIM_BOTTOM == 0 else 0.74
    return [x0 + 0.15 * w, y0 + 0.25 * h, x1 - 0.15 * w, y0 + bottom * h]


def straight_edges_in(img, fb):
    """long straight horizontal / vertical edges inside the face box (a picture's edge; a face has none)"""
    x0, y0, x1, y1 = [int(v) for v in fb]
    w, h = x1 - x0, y1 - y0
    sx0, sy0, sx1, sy1 = x0 + int(0.12 * w), y0 + int(0.12 * h), x1 - int(0.12 * w), y1 - int(0.08 * h)
    roi = img[max(0, sy0):sy1, max(0, sx0):sx1]
    if roi.size == 0:
        return []
    g = cv2.cvtColor(roi, cv2.COLOR_RGB2GRAY)
    e = cv2.Canny(g, 60, 160)
    lines = cv2.HoughLinesP(e, 1, np.pi / 180, threshold=60, minLineLength=int(0.55 * min(roi.shape[:2])), maxLineGap=4)
    out = []
    for l in (lines if lines is not None else []):
        a, b, c, d = l[0]
        ang = abs(np.degrees(np.arctan2(d - b, c - a))) % 180
        if min(ang, 180 - ang) < 3 or abs(ang - 90) < 3:
            # the edge must be a step: one side differs from the other along the whole line
            out.append([int(a + sx0), int(b + sy0), int(c + sx0), int(d + sy0)])
    return out


# ---------------------------------------------------------------- crops
def save_crop(img, path, boxes, zones=None, full=False, note=None):
    """img RGB. boxes = [(box, (r,g,b))]. full = the whole frame (with the zones), else a crop around the boxes."""
    im = img.copy()
    H, W = im.shape[:2]
    if zones:
        ov = im.copy()
        for x0, y0, x1, y1, _ in zones["fail"]:
            cv2.rectangle(ov, (int(x0), int(y0)), (int(x1), int(y1)), (255, 60, 60), -1)
        cv2.rectangle(ov, (0, 0), (int(zones["edge_x"]), H), (255, 160, 0), -1)
        cv2.rectangle(ov, (W - int(zones["edge_x"]), 0), (W, H), (255, 160, 0), -1)
        im = cv2.addWeighted(ov, 0.28, im, 0.72, 0)
    for b, col in boxes:
        if len(b) == 4:
            cv2.rectangle(im, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])), col, max(2, W // 300))
    if not full:
        bb = [b for b, _ in boxes if len(b) == 4]
        X0 = min(b[0] for b in bb); Y0 = min(b[1] for b in bb); X1 = max(b[2] for b in bb); Y1 = max(b[3] for b in bb)
        pad = max(60, int(0.15 * max(X1 - X0, Y1 - Y0)))
        cx, cy = (X0 + X1) / 2, (Y0 + Y1) / 2
        half_w, half_h = max((X1 - X0) / 2 + pad, 180), max((Y1 - Y0) / 2 + pad, 180)
        im = im[int(max(0, cy - half_h)):int(min(H, cy + half_h)), int(max(0, cx - half_w)):int(min(W, cx + half_w))]
    s = min(1.0, 720 / max(im.shape[:2]))
    if s < 1:
        im = cv2.resize(im, (int(im.shape[1] * s), int(im.shape[0] * s)), interpolation=cv2.INTER_AREA)
    if note:
        cv2.rectangle(im, (0, 0), (im.shape[1], 26), (0, 0, 0), -1)
        cv2.putText(im, note[:90], (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 1, cv2.LINE_AA)
    cv2.imwrite(path, cv2.cvtColor(im, cv2.COLOR_RGB2BGR))


def strip(imgs, path, labels, masks=None, grid=None):
    row = []
    for k, im in enumerate(imgs):
        im = im.copy()
        if masks is not None and masks[k] is not None and grid:
            m = masks[k]
            ch, cw = im.shape[0] / m.shape[0], im.shape[1] / m.shape[1]
            for (r, c) in zip(*np.nonzero(m)):
                cv2.rectangle(im, (int(c * cw), int(r * ch)), (int((c + 1) * cw), int((r + 1) * ch)), (255, 0, 0), 3)
        s = 640 / im.shape[0]
        im = cv2.resize(im, (int(im.shape[1] * s), 640), interpolation=cv2.INTER_AREA)
        cv2.rectangle(im, (0, 0), (im.shape[1], 24), (0, 0, 0), -1)
        cv2.putText(im, labels[k], (6, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 1, cv2.LINE_AA)
        row.append(im)
    cv2.imwrite(path, cv2.cvtColor(np.hstack(row), cv2.COLOR_RGB2BGR))


# ---------------------------------------------------------------- audio
def audio_checks(path, a):
    out, info = [], {}
    r = run(["ffmpeg", "-nostats", "-i", path, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"], text=True)
    txt = r.stderr
    m = re.search(r"Integrated loudness:\s+I:\s+(-?[\d.]+) LUFS", txt)
    tp = re.search(r"True peak:\s+Peak:\s+(-?[\d.inf]+) dBFS", txt)
    lra = re.search(r"Loudness range:\s+LRA:\s+([\d.]+) LU", txt)
    if m:
        info["lufs"] = float(m.group(1))
        dev = info["lufs"] - a.target_lufs
        if abs(dev) > a.lufs_tol:
            out.append({"rule": "loudness", "severity": "fail", "t": 0, "frame": 0,
                        "detail": f"{info['lufs']:.1f} LUFS, the target is {a.target_lufs:.1f} ({dev:+.1f} LU)"})
    if tp:
        info["true_peak"] = float(tp.group(1)) if "inf" not in tp.group(1) else -99.0
        if info["true_peak"] > a.max_tp:
            out.append({"rule": "true_peak", "severity": "fail", "t": 0, "frame": 0,
                        "detail": f"true peak {info['true_peak']:.1f} dBTP, the limit is {a.max_tp:.1f} (it clips after the app's encode)"})
    if lra:
        info["lra"] = float(lra.group(1))
    r = run(["ffmpeg", "-nostats", "-i", path, "-vn", "-af", "silencedetect=n=-50dB:d=0.8", "-f", "null", "-"], text=True)
    for s, e in re.findall(r"silence_end: ([\d.]+) \| silence_duration: ([\d.]+)", r.stderr):
        end, dur = float(s), float(e)
        start = end - dur
        if start > 0.3 and end < a._dur - 0.3:
            out.append({"rule": "silence", "severity": "warn", "t": round(start, 2), "frame": int(start * a._fps),
                        "detail": f"{dur:.2f} s of silence (under -50 dB) inside the video"})
    return out, info


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("render")
    ap.add_argument("--target-lufs", type=float, default=-14.0)
    ap.add_argument("--lufs-tol", type=float, default=1.5)
    ap.add_argument("--max-tp", type=float, default=-1.0)
    ap.add_argument("--expect-sounds")
    ap.add_argument("--boxes")
    ap.add_argument("--platform", default="both", choices=["both", "instagram", "tiktok"])
    ap.add_argument("--every", type=int, default=0)
    ap.add_argument("--out")
    ap.add_argument("--keep-frames", action="store_true")
    ap.add_argument("--faces", default="auto", help="auto (engine/face if present, else Vision) | vision | a face_track.py JSON")
    ap.add_argument("--matte-check", help="the check.json of engine/matte/sam2_matte.py for the cut-out in this render")
    ap.add_argument("--matte-offset", type=int, default=0, help="the render frame of the matte's frame 0")
    a = ap.parse_args()
    t_start = time.time()
    R = os.path.abspath(a.render)
    if not os.path.exists(R):
        print("no file:", R); sys.exit(2)
    P = probe(R)
    W, H, fps, N = P["w"], P["h"], P["fps"], P["nb_frames"]
    a._fps, a._dur = fps, P["duration"]
    out = os.path.abspath(a.out or os.path.join(os.path.dirname(R), os.path.splitext(os.path.basename(R))[0] + ".qc"))
    crops = os.path.join(out, "crops")
    os.makedirs(crops, exist_ok=True)
    for old in os.listdir(crops):                     # the crops of an earlier run of this report
        if old.endswith(".png") and re.match(r"\d{3}_(fail|warn)_", old):
            os.remove(os.path.join(crops, old))
    framedir = os.path.join(out, "frames")
    zones = Z.zones_for(a.platform, W, H)
    F = []        # findings

    # 1. the small frames
    S = signatures(R, W, H)
    N = len(S)
    ME = motion_events(S, fps)
    every = a.every or max(1, int(round(fps / 3)))
    want = set(range(0, N, every)) | {0, N - 1}
    for c in ME["changes"]:
        want |= {x for x in (c - 2, c - 1, c, c + 1, c + 2) if 0 <= x < N}   # the cut frame and 2 frames each side (text_linger / text_early)
    extra = set()
    for f in ME["flashes"]:
        extra |= {f["frame"] - 1, f["frame"], min(N - 1, f["frame"] + f["len"])}
    for s in ME["splits"]:
        extra |= {s["a"] - 1, s["a"], s["b"]}
    paths = extract(R, sorted(want | extra), framedir)
    sampled = sorted(want & set(paths))
    V = vision({f: paths[f] for f in sampled}, out)

    def rgb(f):
        return cv2.cvtColor(cv2.imread(paths[f]), cv2.COLOR_BGR2RGB)

    # 2. the per-frame text + face checks
    raw = []      # (rule, frame, key, box(es), detail)
    VAL = {}      # (rule, frame, key) -> the contrast ratio (to tell a fade from a held problem)
    TRGB = {}     # (rule, frame, key) -> the text colour
    face_track = {}
    sub_votes = defaultdict(list)
    texts_of = {}
    # THE TEXT MEASURES of a frame (contrast), and DECORATIVE text taken out: big background type at under 1.35:1 (in one test: giant
    # "searsear" / "focus" words behind the UI cards) is a texture, not text to read.
    def prepare(f):
        res = V[f]
        img = rgb(f)
        T = []
        for t in usable_texts(res, H):
            c = text_contrast(img, t["box"])
            t["_c"] = c
            hgt = t["box"][3] - t["box"][1]
            if c and c["ratio"] < DECOR_RATIO and c["dE"] < DECOR_DE and hgt > DECOR_H * H:
                continue
            T.append(t)
        fb = faces_of(res, W, H)
        return T, (fb[0] if fb else None)

    # THE FACE: engine/face (MediaPipe, forehead to chin) when it is there, else Apple Vision (qc.py trims its box)
    EF = None
    if a.faces == "auto":
        EF = FACES.engine_faces(R, os.path.join(out, "faces.json"))
    elif a.faces not in ("vision", "auto"):
        EF = FACES.read_faces(a.faces)
    face_src = "engine/face (MediaPipe)" if EF is not None else "Apple Vision"
    global FACE_TRIM_BOTTOM
    FACE_TRIM_BOTTOM = 0.0 if EF is not None else 0.15
    for f in sampled:
        T, fb = prepare(f)
        texts_of[f] = T
        face_track[f] = (EF.get(f) if EF is not None else fb)
        for t in T:
            b = t["box"]
            sub_votes[int(((b[1] + b[3]) / 2) // (0.02 * H))].append((f, t))
    # the subtitle band = the y band that holds text on the most sampled frames, with many different words
    band = None
    if sub_votes:
        best = max(sub_votes.items(), key=lambda kv: (len({f for f, _ in kv[1]}), len({norm_text(t["s"]) for _, t in kv[1]})))
        frames_with = len({f for f, _ in best[1]})
        words = len({norm_text(t["s"]) for _, t in best[1]})
        if frames_with >= 0.2 * len(sampled) and words >= 0.5 * frames_with:
            hs = [t["box"][3] - t["box"][1] for _, t in best[1]]
            cy = np.median([(t["box"][1] + t["box"][3]) / 2 for _, t in best[1]])
            band = {"cy": float(cy), "h": float(np.median(hs)), "frames": frames_with, "words": words}

    def is_sub(t):
        if not band:
            return False
        b = t["box"]
        return abs((b[1] + b[3]) / 2 - band["cy"]) < 0.5 * band["h"] and 0.6 * band["h"] < (b[3] - b[1]) < 1.6 * band["h"]

    def check_frame(f, T, fb):
        raw = []
        img = None
        for t in T:
            b = t["box"]
            key = norm_text(t["s"])
            # frame edge + safe zone
            if zones:
                ex = zones["edge_x"]
                if b[0] < ex or b[2] > W - ex:
                    over = max(ex - b[0], b[2] - (W - ex))
                    raw.append(("frame_edge" if over >= EDGE_SLACK * W else "frame_edge_near", f, key, [b],
                                f"text x {b[0]}-{b[2]}: {over:.0f} px into the {ex:.0f} px side band (cut off on a tall phone)"))
                elif b[1] < zones["edge_y"] or b[3] > H - zones["edge_y"]:
                    raw.append(("frame_edge", f, key, [b], f"text y {b[1]}-{b[3]}: at the top / bottom edge"))
                for x0, y0, x1, y1, nm in zones["fail"]:
                    iw, ih = inter(b, (x0, y0, x1, y1))
                    if iw * ih > 0.15 * area(b):
                        raw.append(("safe_zone", f, key, [b], f"under the {nm}"))
                        break
            # contrast
            c = t.get("_c")
            if c:
                if c["ratio"] < CONTRAST_WARN and c["dE"] < DE_FAIL:
                    shadow = c.get("edge_good", 0) >= EDGE_GOOD
                    rule = "low_contrast" if (c["ratio"] < CONTRAST_FAIL and not shadow) else "weak_contrast"
                    VAL[(rule, f, key)] = c["ratio"]
                    TRGB[(rule, f, key)] = c["text_rgb"]
                    raw.append((rule, f, key, [b], f"contrast {c['ratio']}:1, colour difference dE {c['dE']} (text {c['text_rgb']} on {c['bg_rgb']})"
                                + (f"; an outline / shadow gives 3:1 on {100 * c['edge_good']:.0f} % of its edge" if shadow else "")))
                else:
                    sl = c["slices"]
                    bad = [k for k in range(len(sl) - 1) if sl[k] is not None and sl[k + 1] is not None and sl[k] < SLICE_FAIL and sl[k + 1] < SLICE_FAIL]
                    if bad and len(key.replace(" ", "")) >= 4:
                        VAL[("washout", f, key)] = min(x for x in sl if x is not None)
                        raw.append(("washout", f, key, [b], f"part of the line washes out: slices {bad[0]}-{bad[-1] + 1} of {len(sl)} under {SLICE_FAIL}:1 (whole line {c['ratio']}:1)"))
            # text over the face
            if fb:
                kz, core = face_key(fb), face_core(fb)
                iw, ih = inter(b, kz)
                cw, ch = inter(b, core)
                if iw * ih > 0.10 * area(b) or iw * ih > 0.03 * area(kz):
                    raw.append(("text_on_face", f, key, [b, fb], f"the text covers {100 * iw * ih / area(kz):.0f} % of the eyes-to-mouth part of the face"))
                elif cw * ch > FACE_TEXT_FRAC * area(b):
                    raw.append(("text_on_chin", f, key, [b, fb], "the text sits on the chin or the forehead (not on the eyes or the mouth)"))
        # text touching text
        for i in range(len(T)):
            for j in range(i + 1, len(T)):
                A, B = T[i]["box"], T[j]["box"]
                iw, ih = inter(A, B)
                hmin = min(A[3] - A[1], B[3] - B[1])
                if iw > 0 and ih > TOUCH_FRAC * hmin:
                    raw.append(("text_touch", f, norm_text(T[i]["s"]) + " | " + norm_text(T[j]["s"]), [A, B],
                                f"'{T[i]['s'][:30]}' and '{T[j]['s'][:30]}' overlap by {iw} x {ih} px"))
                elif band and (is_sub(T[i]) != is_sub(T[j])):
                    gap_y = max(A[1], B[1]) - min(A[3], B[3])
                    gap_x = max(A[0], B[0]) - min(A[2], B[2])
                    if gap_y < CROWD_PX * band["h"] and gap_x < CROWD_PX * band["h"] and not (iw > 0 and ih > TOUCH_FRAC * hmin):
                        raw.append(("subtitle_crowd", f, norm_text(T[i]["s"]) + " | " + norm_text(T[j]["s"]), [A, B],
                                    f"'{T[i]['s'][:30]}' and '{T[j]['s'][:30]}' are {max(gap_x, gap_y)} px apart on the subtitle line"))
        # a picture edge across the face
        if fb:
            L = straight_edges_in(rgb(f), fb)
            if L:
                raw.append(("picture_on_face", f, "edge", [fb] + [[min(l[0], l[2]), min(l[1], l[3]), max(l[0], l[2]) + 2, max(l[1], l[3]) + 2] for l in L[:3]],
                            f"{len(L)} straight edge(s) across the face (a picture or card over it?)"))
        return raw

    for f in sampled:
        raw += check_frame(f, texts_of[f], face_track[f])

    # TEXT LINGER / EARLY at a cut (the rule "everything changes on the cut frame"):
    # a text of the old shot still on the first 1-2 frames of the new shot, or a text of the new shot already on the last frame of the old one
    def cont(a_, b_):   # the same text, or one grows from the other (word-by-word subtitles: "if you" -> "if you wanna")
        return a_ == b_ or a_.startswith(b_ + " ") or b_.startswith(a_ + " ")

    chg = set(ME["changes"])

    def has(f, key, box):
        if f not in texts_of:
            return None
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        return any(cont(norm_text(t["s"]), key) and abs((t["box"][0] + t["box"][2]) / 2 - cx) < 0.05 * W and abs((t["box"][1] + t["box"][3]) / 2 - cy) < 0.03 * H
                   for t in texts_of[f])
    for c in ME["changes"]:
        if any(x not in texts_of for x in (c - 2, c - 1, c, c + 1, c + 2)):
            continue
        if any(x in chg for x in (c - 3, c - 2, c - 1, c + 1, c + 2, c + 3)):
            continue    # changes on several frames in a row = an animated transition, not one cut
        for t in texts_of[c]:
            key, b = norm_text(t["s"]), t["box"]
            if len(key) < 2:
                continue
            if has(c - 1, key, b) and not has(c + 2, key, b):
                n_ = 1 if not has(c + 1, key, b) else 2
                raw.append(("text_linger", c, key, [b], f"'{t['s'][:30]}' of the old shot stays {n_} frame(s) into the new shot (the cut is frame {c})"))
            if has(c + 1, key, b) and not has(c - 2, key, b) and has(c - 1, key, b):
                raw.append(("text_early", c - 1, key, [b], f"'{t['s'][:30]}' comes in 1 frame before the cut (frame {c})"))

    # the face gone while the rest of the frame stays (a picture over the whole face)
    sf = sampled
    for k, f in enumerate(sf):
        if face_track[f] is not None:
            continue
        prev = next((sf[j] for j in range(k - 1, -1, -1) if face_track[sf[j]] is not None and f - sf[j] <= fps), None)
        nxt = next((sf[j] for j in range(k + 1, len(sf)) if face_track[sf[j]] is not None and sf[j] - f <= fps), None)
        if prev is None or nxt is None:
            continue
        pb, nb = face_track[prev], face_track[nxt]
        iw, ih = inter(pb, nb)
        if iw * ih < 0.3 * min(area(pb), area(nb)):
            continue
        sh, sw = S.shape[1:3]
        sx, sy = sw / W, sh / H
        m = np.ones((sh, sw), bool)
        cx0, cy0, cx1, cy1 = pb
        pw, ph = cx1 - cx0, cy1 - cy0
        m[int(max(0, (cy0 - 0.4 * ph) * sy)):int(min(sh, (cy1 + 0.4 * ph) * sy)), int(max(0, (cx0 - 0.4 * pw) * sx)):int(min(sw, (cx1 + 0.4 * pw) * sx))] = False
        d_out = np.abs(S[f].astype(np.int16) - S[prev].astype(np.int16)).mean(2)[m].mean()
        d_in = np.abs(S[f].astype(np.int16) - S[prev].astype(np.int16)).mean(2)[~m].mean()
        if d_out < 12 and d_in > 25:
            raw.append(("picture_on_face", f, "hidden", [pb], f"the face is gone here but the frame around it stays (inside {d_in:.0f}, around {d_out:.0f}): a picture over the face?"))

    # boxes JSON (optional)
    if a.boxes:
        B = json.load(open(a.boxes))
        els = B.get("elements", [])
        textk = {"text", "subtitle", "title", "caption"}
        per_frame = defaultdict(list)
        for e in els:
            for fr in range(int(e["from"]), int(e["to"]) + 1):
                bx = (e.get("boxes") or {}).get(str(fr), e.get("box"))
                if bx:
                    per_frame[fr].append((e, bx))
        for fr, lst in sorted(per_frame.items()):
            for e, bx in lst:
                if e["kind"] in textk and zones:
                    if bx[0] < zones["edge_x"] or bx[2] > W - zones["edge_x"]:
                        raw.append(("frame_edge", fr, "box:" + e["id"], [bx], f"element {e['id']} x {bx[0]}-{bx[2]} (from the boxes file)"))
                    for x0, y0, x1, y1, nm in zones["fail"]:
                        iw, ih = inter(bx, (x0, y0, x1, y1))
                        if iw * ih > 0.15 * area(bx):
                            raw.append(("safe_zone", fr, "box:" + e["id"], [bx], f"element {e['id']} under the {nm} (from the boxes file)"))
                            break
                if e["kind"] not in textk and fr in face_track and face_track[fr] and not e.get("allow_face"):
                    fb = face_track[fr]
                    iw, ih = inter(bx, fb)
                    if iw * ih > 0.03 * area(fb):
                        raw.append(("picture_on_face", fr, "box:" + e["id"], [bx, fb], f"element {e['id']} covers {100 * iw * ih / area(fb):.0f} % of the face"))
            tl = [(e, bx) for e, bx in lst if e["kind"] in textk]
            for i in range(len(tl)):
                for j in range(i + 1, len(tl)):
                    iw, ih = inter(tl[i][1], tl[j][1])
                    if iw > 0 and ih > 0:
                        raw.append(("text_touch", fr, "box:" + tl[i][0]["id"] + "|" + tl[j][0]["id"], [tl[i][1], tl[j][1]],
                                    f"elements {tl[i][0]['id']} and {tl[j][0]['id']} overlap {iw} x {ih} px (from the boxes file)"))

    # 3. group the per-frame results: one finding per rule + text + place, with every frame it was seen on
    def group(raw):
        groups = []
        for rule, f, key, boxes, detail in raw:
            b0 = boxes[0]
            c = ((b0[0] + b0[2]) / 2, (b0[1] + b0[3]) / 2)
            g = next((g for g in groups if g["rule"] == rule and g["key"] == key and abs(g["c"][0] - c[0]) < 0.06 * H
                      and abs(g["c"][1] - c[1]) < 0.06 * H and min(abs(f - x) for x in g["frames"]) <= fps), None)
            if g is None:
                g = {"rule": rule, "key": key, "c": c, "frames": [], "boxes": boxes, "detail": detail, "vals": [],
                     "trgb": TRGB.get((rule, f, key), [0, 0, 0])}
                groups.append(g)
            if f not in g["frames"]:
                g["frames"].append(f)
                if (rule, f, key) in VAL:
                    g["vals"].append(VAL[(rule, f, key)])
        return groups

    def fade_of(g, fr):
        cx, cy = g["c"]
        top = max(g["vals"])
        for f2 in sorted(texts_of):
            if not (fr[-1] < f2 <= fr[-1] + fps / 2 or fr[0] - fps / 2 <= f2 < fr[0]):
                continue
            for t in texts_of[f2]:
                b = t["box"]; c_ = t.get("_c")
                k2 = norm_text(t["s"])
                same = k2 == g["key"] or k2.startswith(g["key"] + " ") or g["key"].startswith(k2 + " ")
                if c_ and same and abs((b[0] + b[2]) / 2 - cx) < 0.08 * W and abs((b[1] + b[3]) / 2 - cy) < 0.05 * H \
                        and c_["ratio"] >= max(CONTRAST_FAIL, 1.25 * top):
                    # a fade / blur changes the TEXT's own colour; a new background under the same text colour is not a fade
                    if c_["ratio"] >= CONTRAST_WARN or sum(abs(x - y) for x, y in zip(c_["text_rgb"], g["trgb"])) > 30:
                        return f2, c_["ratio"]
        return None

    groups = group(raw)
    # THE CONFIRMATION PASS: a text finding seen on one sampled frame only is looked for 3 frames before and after. Seen again = it stays on
    # screen (a FAIL); not seen again = an animation in transit (a WARN).
    single = [g for g in groups if len(g["frames"]) == 1 and not g["key"].startswith("box:")]
    conf = sorted({g["frames"][0] + d for g in single for d in (-CONFIRM_STEP, -1, 1, CONFIRM_STEP)} - set(paths))
    conf = [c for c in conf if 0 <= c < N]
    if conf:
        paths.update(extract(R, conf, framedir))
        V.update(vision({f: paths[f] for f in conf if f in paths}, out))
        more = []
        for f in conf:
            if f in V:
                T, fb = prepare(f)
                more += check_frame(f, T, EF.get(f) if EF is not None else fb)
        keys = {(g["rule"], g["key"]) for g in single}
        raw += [r_ for r_ in more if (r_[0], r_[2]) in keys]
        groups = group(raw)
        sset = set(sampled)
        groups = [g for g in groups if any(f in sset for f in g["frames"]) or g["key"].startswith("box:")]
    for g in groups:
        fr = sorted(set(g["frames"]))
        span = fr[-1] - fr[0]
        if g["key"].startswith("box:"):
            sev = "fail"
        elif g["rule"] in ("picture_on_face",) and g["key"] == "edge":
            sev = "fail" if len(fr) >= 3 else "warn"
        elif g["rule"] in ("subtitle_crowd", "weak_contrast", "frame_edge_near", "text_linger", "text_early", "text_on_chin"):
            sev = "warn"
        elif g["rule"] in ("low_contrast", "washout") and g["vals"]:
            # a fade changes the contrast from frame to frame; a real problem holds it. A FADE / BLUR IN OR OUT: the same text reads well
            # within half a second after (or before) the flagged frames.
            fade = fade_of(g, fr)
            if fade is not None:
                g["detail"] += f" (a fade or blur: the same text has {fade[1]}:1 at {fade[0] / fps:.2f} s)"
            sev = "fail" if (len(fr) >= 2 and max(g["vals"]) / min(g["vals"]) < 1.15 and fade is None) else "warn"
        else:
            sev = "fail" if len(fr) >= 2 else "warn"
        F.append({"rule": g["rule"], "severity": sev, "frame": fr[0], "t": round(fr[0] / fps, 3), "t_end": round(fr[-1] / fps, 3),
                  "frames_seen": len(fr), "frames": fr[:40], "text": g["key"], "box": [int(v) for v in g["boxes"][0]], "detail": g["detail"], "_boxes": g["boxes"], "_frame": fr[0]})

    # many WEAK CONTRAST warnings (a style: light subtitles with a shadow on a light shirt) = ONE summary line, so the report stays short
    for rule_, what_ in (("text_on_chin", "text lines sit on the chin or the forehead"),):
        ch_ = [x for x in F if x["rule"] == rule_]
        if len(ch_) > 3:
            F = [x for x in F if x["rule"] != rule_]
            one = dict(ch_[0])
            one["detail"] = f"{len(ch_)} {what_} at " + ", ".join(f"{x['t']:.1f}" for x in ch_[:20]) + " s"
            one["text"] = "(summary)"
            F.append(one)
    wk = [x for x in F if x["rule"] == "weak_contrast"]
    if len(wk) > 3:
        F = [x for x in F if x["rule"] != "weak_contrast"]
        worst = min(wk, key=lambda x: float(re.search(r"contrast ([\d.]+):1", x["detail"]).group(1)))
        worst = dict(worst)
        worst["detail"] = (f"{len(wk)} text lines have a weak contrast (1.5-2:1, or under 1.5:1 with an outline / shadow) at "
                           + ", ".join(f"{x['t']:.1f}" for x in wk[:20]) + (" ..." if len(wk) > 20 else "") + " s. The worst: " + worst["detail"])
        worst["text"] = "(summary)"
        F.append(worst)

    # 4. motion findings
    burst = sorted(fl["frame"] for fl in ME["flashes"])
    for fl in ME["flashes"]:
        i = fl["frame"]
        near = sum(1 for x in burst if abs(x - i) <= fps)
        close = sum(1 for x in burst if abs(x - i) <= fps / 4)
        sev = "warn" if (near >= 3 or close >= 2) else "fail"   # 3+ in one second, or 2+ in a quarter second = a flicker effect
        F.append({"rule": "flash", "severity": sev, "frame": i, "t": round(i / fps, 3), "t_end": round((i + fl["len"] - 1) / fps, 3),
                  "frames_seen": fl["len"], "text": "",
                  "detail": f"{fl['len']} stray frame(s): {fl['cells']} areas differ from the frames before and after, which match each other"
                  + (" (part of a flicker effect: check that it is on purpose)" if sev == "warn" else ""),
                  "_strip": [i - 1, i, i + fl["len"]], "_mask": fl["mask"]})
    for s in ME["splits"]:
        F.append({"rule": "split_change", "severity": "warn", "frame": s["a"], "t": round(s["a"] / fps, 3), "t_end": round(s["b"] / fps, 3),
                  "frames_seen": 2, "text": "",
                  "detail": f"one part of the frame changes on frame {s['a']} and another part {s['b'] - s['a']} frame(s) later on {s['b']}: not on one frame",
                  "_strip": [s["a"] - 1, s["a"], s["b"]], "_masks": [None, s["ma"], s["mb"]]})

    # 5. black + frozen frames (ffmpeg)
    r = run(["ffmpeg", "-nostats", "-i", R, "-an", "-vf", "blackdetect=d=0:pix_th=0.02,freezedetect=n=0.002:d=2", "-f", "null", "-"], text=True)
    for s, e in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r.stderr):
        s, e = float(s), float(e)
        at_end = e >= P["duration"] - 1.5 / fps
        F.append({"rule": "black", "severity": "warn" if (at_end or s == 0) else "fail", "frame": int(round(s * fps)), "t": round(s, 3), "t_end": round(e, 3),
                  "frames_seen": max(1, int(round((e - s) * fps))), "text": "",
                  "detail": f"black frames {s:.2f}-{e:.2f} s" + (" (at the end)" if at_end else " (at the start)" if s == 0 else ""),
                  "_strip": [max(0, int(round(s * fps)) - 1), min(N - 1, int(round(s * fps)))]})
    for s in re.findall(r"freeze_start: ([\d.]+)", r.stderr):
        d = re.search(r"freeze_start: " + re.escape(s) + r".*?freeze_duration: ([\d.]+)", r.stderr, re.S)
        F.append({"rule": "freeze", "severity": "warn", "frame": int(float(s) * fps), "t": round(float(s), 3), "t_end": round(float(s) + float(d.group(1)) if d else float(s), 3),
                  "frames_seen": 0, "text": "", "detail": f"the picture does not change for {float(d.group(1)) if d else 0:.1f} s (a hung render, or a still on purpose?)"})

    # 6. audio
    audio = {}
    if P["audio"]:
        af, audio = audio_checks(R, a)
        F += af
        if a.expect_sounds:
            SL = SND.read_sounds(a.expect_sounds, fps)
            res = SND.check(R, SL, os.path.dirname(os.path.abspath(a.expect_sounds)))
            audio["sounds"] = res
            for s, x in zip(SL, res):
                if not x.get("heard") and not s.get("decoy"):
                    F.append({"rule": "sound", "severity": "fail", "frame": int(round(x["t"] * fps)), "t": x["t"], "text": x["name"],
                              "detail": f"planned sound '{x['name']}' at {x['t']:.2f} s not found in the file: {x.get('why', '')}"})
                elif x.get("heard") and s.get("decoy"):
                    F.append({"rule": "sound", "severity": "warn", "frame": int(round(x["t"] * fps)), "t": x["t"], "text": x["name"],
                              "detail": "a DECOY sound (a test entry with no sound) was matched: a false alarm of the sound check"})
                elif x.get("note") and ("against the other sounds" in x["note"] or "ms from" in x["note"]):
                    F.append({"rule": "sound", "severity": "warn", "frame": int(round(x["t"] * fps)), "t": x["t"], "text": x["name"],
                              "detail": f"'{x['name']}': {x['note']}"})
    else:
        F.append({"rule": "loudness", "severity": "fail", "t": 0, "frame": 0, "text": "", "detail": "the render has no audio stream"})

    # 7. THE CUT-OUT: engine/matte/sam2_matte.py checks its own matte (room leaks, lost body parts)
    # and writes check.json. Its flags come into this report (the frame + --matte-offset = the render frame).
    matte_note = None
    if a.matte_check:
        try:
            MC = json.load(open(a.matte_check))
            for fl in MC.get("flags", []):
                m_ = re.match(r"(LEAK|DROP) f(\d+)", fl)
                if not m_:
                    continue
                fr_ = int(m_.group(2)) + a.matte_offset
                F.append({"rule": "matte_leak" if m_.group(1) == "LEAK" else "matte_drop", "severity": "fail" if m_.group(1) == "LEAK" else "warn",
                          "frame": fr_, "t": round(fr_ / fps, 3), "text": "", "detail": "matte check: " + fl})
            matte_note = f"{len(MC.get('flags', []))} flag(s) from {a.matte_check}; edge flicker {MC.get('edge_flicker')}"
        except Exception as e:
            matte_note = f"cannot read {a.matte_check}: {e}"

    # 8. crops
    F.sort(key=lambda x: (x["severity"] != "fail", x["t"], x["rule"]))
    for n, x in enumerate(F):
        name = f"{n + 1:03d}_{x['severity']}_{x['rule']}_f{x['frame']}.png"
        p = os.path.join(crops, name)
        try:
            if "_boxes" in x:
                img = rgb(x["_frame"])
                cols = [(255, 0, 0), (0, 120, 255), (255, 200, 0), (255, 200, 0)]
                bx = [(b, cols[min(k, 3)]) for k, b in enumerate(x["_boxes"])]
                full = x["rule"] in ("safe_zone", "frame_edge", "frame_edge_near")
                save_crop(img, p, bx, zones if full else None, full=full, note=f"{x['rule']} f{x['frame']} {x['t']:.2f}s")
                x["crop"] = os.path.relpath(p, out)
            elif "_strip" in x:
                fr = [k for k in x["_strip"] if k in paths]
                if fr:
                    masks = x.get("_masks") or ([None, x.get("_mask"), None] if "_mask" in x else None)
                    strip([rgb(k) for k in fr], p, [f"frame {k} ({k / fps:.2f} s)" for k in fr], masks[:len(fr)] if masks else None, grid=True)
                    x["crop"] = os.path.relpath(p, out)
        except Exception as e:  # a crop must never stop the report
            x["crop_error"] = str(e)[:200]
        for k in ("_boxes", "_frame", "_strip", "_mask", "_masks"):
            x.pop(k, None)

    nf = sum(1 for x in F if x["severity"] == "fail")
    nw = sum(1 for x in F if x["severity"] == "warn")
    rep = {"render": R, "probe": P, "settings": {"platform": a.platform, "every": every, "target_lufs": a.target_lufs, "lufs_tol": a.lufs_tol,
           "max_tp": a.max_tp, "boxes": a.boxes, "expect_sounds": a.expect_sounds, "faces": face_src},
           "sampled_frames": len(sampled), "change_frames": len(ME["changes"]), "subtitle_band": band, "audio": audio,
           "summary": {"fail": nf, "warn": nw, "seconds": round(time.time() - t_start, 1)}, "findings": F}
    if matte_note:
        rep["matte_check"] = matte_note
    json.dump(rep, open(os.path.join(out, "qc.json"), "w"), indent=1)
    md = [f"# QC: {os.path.basename(R)}", "",
          f"{W} x {H}, {fps:g} fps, {N} frames, {P['duration']:.2f} s. Sampled {len(sampled)} frames (every {every}th + {len(ME['changes'])} change frames).",
          f"Faces: {face_src}.",
          f"Audio: {audio.get('lufs', '?')} LUFS (target {a.target_lufs}), true peak {audio.get('true_peak', '?')} dBTP.",
          f"**{nf} FAIL, {nw} WARN** ({rep['summary']['seconds']} s).", ""]
    if band:
        md.append(f"Subtitle line: y {band['cy']:.0f} (text height {band['h']:.0f} px).\n")
    if F:
        md += ["| # | severity | rule | time | frames seen | detail | crop |", "|---|---|---|---|---|---|---|"]
        for n, x in enumerate(F):
            tt = f"{x['t']:.2f}" + (f"-{x['t_end']:.2f}" if x.get("t_end") and x["t_end"] != x["t"] else "")
            md.append(f"| {n + 1} | {x['severity'].upper()} | {x['rule']} | {tt} s (f{x['frame']}) | {x.get('frames_seen', '')} | "
                      f"{x['detail'].replace('|', '/')} | {x.get('crop', '')} |")
    if audio.get("sounds"):
        hs = audio["sounds"]
        md += ["", f"Sounds: {sum(1 for s in hs if s.get('heard'))} of {len(hs)} found in the file."]
    open(os.path.join(out, "qc.md"), "w").write("\n".join(md) + "\n")
    if not a.keep_frames:
        shutil.rmtree(framedir, ignore_errors=True)
    print(f"{os.path.basename(R)}: {nf} FAIL, {nw} WARN -> {out}/qc.md")
    sys.exit(1 if nf else 0)


if __name__ == "__main__":
    main()
