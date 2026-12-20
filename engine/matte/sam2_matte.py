"""sam2_matte.py VIDEO OUT_DIR [--start A] [--end B] [--cuts c1,c2 | --auto-cuts] [--prompts P.json] [--refine gf|cf|none|alpha:DIR]
                [--rin 4] [--rout 8] [--chunk 240] [--webm OUT.webm] [--check-bg R,G,B] [--strict]
A PERSON MATTE + CUT-OUT BUILT ON SAM 2 (the rule: SAM 2 gives the body shape (ears, earrings, hands); an edge model only refines a
thin band round the SAM 2 outline). Why: an older RVM matte lost the person's ears and hoop earrings, so a background grade blurred them
as part of the room.

IN: VIDEO frames A..B-1 (default the whole video). OUT_DIR/matte/matte_%05d.png (0-255 alpha; index 0 = frame A), OUT_DIR/sam2/ (the SAM 2
masks per object + union), OUT_DIR/check.json + check_sheet.jpg, and the cut-out (--webm, VP9 + alpha, straight colour, decontaminated).
STEPS
 1 SHOTS: --cuts (frame numbers of the VIDEO where a new shot starts) or --auto-cuts (ffmpeg scene score > 0.35). SAM 2 restarts on each shot.
 2 PROMPTS: on the first frame of each shot, a person matte gives the person's box + 5 clicks down the body = object 1 (Mac: Apple Vision,
   engine/bin/mac/personmatte; Windows: MediaPipe Selfie Segmenter, Apache-2.0, models/mediapipe/selfie_segmenter.tflite).
   --prompts P.json adds clicks: [{"frame": F, "obj": N, "points": [[x, y, 1 = the person | 0 = not the person], ...], "box": [x0, y0, x1, y1]}]
   (F = a VIDEO frame number; obj 1 adds clicks to the body; obj 2+ = an ear + its earring, a hand that comes in later ...).
   Give each ear/earring its own object: SAM 2 then keeps a hoop that the body object drops.
 3 SAM 2.1 hiera large (Apache-2.0) per shot, in chunks of --chunk frames (each next chunk starts from the last masks of the one before).
   Prompts on another frame of a shot run in their OWN predictor state, forward and back (ONE state with prompts on two frames + a reverse
   pass crashed MPS: "Destination NDArray and Accumulator NDArray cannot have different datatype"). Union of all objects = the person's shape S.
 4 MATTE: S with small holes inside the person filled (a black microphone) and specks under 300 px removed; CORE = erode(S, rin) -> 1,
   OUTSIDE = not dilate(S, rout) -> 0, the BAND between -> the refiner. A piece of S not joined to the main shape that touches the frame
   edge is removed (SAM 2 took a piece of the room), unless an extra object holds it (--keep-edge-pieces: keep them all).
     gf (default) = a colour guided filter (He et al. 2010; no weights) r 4 eps 2e-4 + a temporal blend (half of the frame before, on band
        pixels whose camera colour hardly changed; reset at every cut). In a test: the best commercial-safe result (still-edge flicker 0.008
        vs 0.016 for the old RVM matte).
     cf = closed-form matting (Levin et al. 2008; pymatting, MIT): accurate but stair-step edges on shiny hoops, more flicker (0.018).
     none = S blurred 1 px.   alpha:DIR = an outside alpha (DIR/matte_%05d.png, index 0 = frame A, e.g. MatAnyone 2: NON-COMMERCIAL
        licence) kept to the band.
 5 CUT FIX: on the first frame of each shot, a matte more like the frame before than the frame after
   (or IoU with the frame after < 0.93) becomes a copy of the frame after.
 6 HOLE FILL: a region under 0.95 that the person's alpha fully encloses is filled when it is small
   (< --fill-area, default 1500 px: a see-through earring hole) or grey (mean alpha >= 0.08: a lost hand). The frame edges do NOT count
   as the person (with SAM 2 masks, counting them filled a patch of floor in a corner).
 7 CUT-OUT (--webm): the person's colour F = pymatting estimate_foreground_ml (no old room in the edge); transparent pixels get the
   person's own edge colour (a normalized blur), so VP9 4:2:0 draws no dark or light rim.
 8 CHECKS: frames 0-14, every 2nd frame, the last 3. LEAK = a piece of alpha > 0.5 that is not
   joined to the main shape, touches the frame edge and is 450 px or more (a piece of the room). DROP = the SAM 2 area < 80 % of the median of
   the 10 frames round it (a lost arm, a lost earring). Also the edge flicker (mean |a_k - a_k-1| in a 12 px band round S; and on still
   pixels only). check.json + check_sheet.jpg (each checked frame over --check-bg, flags boxed in red). --strict: exit 1 on a flag.
RUN: ee matte VIDEO OUT_DIR ... (the Editing Engine Python; setup downloads SAM 2.1 large into models/sam2/).
Speed (M5 Pro Mac, 1080 x 1920; a computer with no GPU is much slower): SAM 2 ~1.3 s/frame for the body, ~0.7 s/frame for each extra object state; gf 0.5 s/frame; webm ~1 s/frame.
LICENCES: SAM 2 code + weights Apache-2.0; pymatting MIT; the guided filter = an algorithm, no weights; Apple Vision = a macOS API;
MediaPipe (Windows person matte) Apache-2.0."""
import argparse, json, os, shutil, subprocess, sys, tempfile, time
os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
import numpy as np, cv2

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); import paths  # noqa: E402  (ffmpeg on the PATH, the model folder, the device)
ap = argparse.ArgumentParser()
ap.add_argument("video"); ap.add_argument("out")
ap.add_argument("--start", type=int, default=0); ap.add_argument("--end", type=int, default=-1)
ap.add_argument("--cuts", default=""); ap.add_argument("--auto-cuts", action="store_true")
ap.add_argument("--prompts"); ap.add_argument("--no-auto", action="store_true", help="no automatic body prompt (all prompts from --prompts)")
ap.add_argument("--refine", default="gf"); ap.add_argument("--rin", type=int, default=4); ap.add_argument("--rout", type=int, default=8)
ap.add_argument("--chunk", type=int, default=240); ap.add_argument("--webm"); ap.add_argument("--check-bg", default="128,128,128")
ap.add_argument("--fill-area", type=int, default=1500); ap.add_argument("--keep-edge-pieces", action="store_true"); ap.add_argument("--strict", action="store_true"); ap.add_argument("--skip-sam2", action="store_true", help="reuse OUT/sam2 (re-refine only)")
ap.add_argument("--size", default="auto", choices=["auto", "large", "small", "tiny"],
                help="SAM 2.1 size: auto = large with a GPU (Apple or NVIDIA), small on a CPU-only computer (large is ~10x slower there)")
ap.add_argument("--ckpt"); ap.add_argument("--cfg")
a = ap.parse_args()
_SIZES = {"large": ("sam2.1_hiera_large.pt", "configs/sam2.1/sam2.1_hiera_l.yaml"), "small": ("sam2.1_hiera_small.pt", "configs/sam2.1/sam2.1_hiera_s.yaml"),
          "tiny": ("sam2.1_hiera_tiny.pt", "configs/sam2.1/sam2.1_hiera_t.yaml")}
if a.size == "auto":
    a.size = "large" if paths.device_name() != "cpu" else "small"
    if not os.path.exists(paths.model("sam2", _SIZES[a.size][0])):
        a.size = next((k for k in ("large", "small", "tiny") if os.path.exists(paths.model("sam2", _SIZES[k][0]))), a.size)
a.ckpt = a.ckpt or paths.model("sam2", _SIZES[a.size][0]); a.cfg = a.cfg or _SIZES[a.size][1]
if not os.path.exists(a.ckpt):
    raise SystemExit(f"no SAM 2 model at {a.ckpt}: run the Editing Engine setup again")
T0 = time.time()
log = lambda *x: print(f"[{time.time() - T0:6.0f}s]", *x, flush=True)

# ---------- 1 frames + shots
pr = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                                "stream=width,height,r_frame_rate,nb_read_packets", "-of", "json", a.video], capture_output=True, text=True).stdout)["streams"][0]
W, H = int(pr["width"]), int(pr["height"]); num, den = pr["r_frame_rate"].split("/"); FPS = float(num) / float(den)
A = a.start; B = int(pr["nb_read_packets"]) if a.end < 0 else a.end; N = B - A
FR = os.path.join(a.out, "frames"); MD = os.path.join(a.out, "matte"); SD = os.path.join(a.out, "sam2")
for d in (FR, MD, SD + "/union"): os.makedirs(d, exist_ok=True)
if len([f for f in os.listdir(FR) if f.endswith(".png")]) != N:
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", a.video, "-vf", f"select='between(n\\,{A}\\,{B - 1})'", "-fps_mode", "passthrough",
                    "-start_number", "0", os.path.join(FR, "%05d.png")], check=True)
assert len([f for f in os.listdir(FR) if f.endswith(".png")]) == N, "frame count"
frame = lambda i: cv2.cvtColor(cv2.imread(f"{FR}/{i:05d}.png"), cv2.COLOR_BGR2RGB).astype(np.float32) / 255
cuts = sorted({int(c) - A for c in a.cuts.split(",") if c.strip()} if a.cuts else set())
if a.auto_cuts:
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "info", "-i", a.video, "-vf", f"select='between(n\\,{A}\\,{B - 1})*gt(scene\\,0.35)',showinfo", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    for ln in r.splitlines():
        if "showinfo" in ln and " n:" in ln and "pts_time:" in ln:
            t = float(ln.split("pts_time:")[1].split()[0]); cuts.append(int(round(t * FPS)) - A)
    cuts = sorted({c for c in cuts if 0 < c < N})
shots = [(s, e) for s, e in zip([0] + [c for c in cuts if 0 < c < N], [c for c in cuts if 0 < c < N] + [N]) if e > s]
log(f"{N} frames ({A}-{B - 1}) at {FPS:.3f} fps, {W}x{H}, shots {shots}")

ell = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


# ---------- 2 + 3 SAM 2
PERSONMATTE = os.path.join(paths.ENGINE, "bin", "mac", "personmatte")
_SEG = []


def person_mask(i):
    """An 8-bit person matte of frame i (white = the person), the size of the video. Mac: Apple Vision (accurate); else MediaPipe."""
    if paths.IS_MAC and os.path.exists(PERSONMATTE) and os.environ.get("ENGINE_MATTE_PROMPT") != "mediapipe":
        tmp = tempfile.mkdtemp(prefix="pm_")
        with open(tmp + "/t.txt", "w") as f:
            f.write(f"{(A + i + 0.25) / FPS:.6f}\n")
        subprocess.run([PERSONMATTE, a.video, tmp, tmp + "/t.txt"], check=True, capture_output=True)
        m = cv2.imread(tmp + "/matte_00000.png", 0); shutil.rmtree(tmp)
        return m
    import mediapipe as mp
    from mediapipe.tasks import python as mpt
    from mediapipe.tasks.python import vision as mpv
    if not _SEG:
        opts = mpv.ImageSegmenterOptions(base_options=mpt.BaseOptions(model_asset_buffer=paths.read_bytes(paths.model("mediapipe", "selfie_segmenter.tflite"))),
                                         output_confidence_masks=True, output_category_mask=False)
        _SEG.append(mpv.ImageSegmenter.create_from_options(opts))
    rgb = cv2.cvtColor(cv2.imread(f"{FR}/{i:05d}.png"), cv2.COLOR_BGR2RGB)
    res = _SEG[0].segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
    conf = res.confidence_masks[-1].numpy_view()
    return cv2.resize((conf * 255).clip(0, 255).astype(np.uint8), (W, H), interpolation=cv2.INTER_LINEAR)


def vision_prompt(i):
    m = person_mask(i)
    if m is None or (m > 127).sum() < 0.004 * W * H: return None
    b = (m > 127).astype(np.uint8); n, lab, st, _ = cv2.connectedComponentsWithStats(b)
    keep = np.isin(lab, [j for j in range(1, n) if st[j, cv2.CC_STAT_AREA] > 0.004 * W * H]).astype(np.uint8)
    ys, xs = np.nonzero(keep)
    box = [max(0, xs.min() - 0.02 * W), max(0, ys.min() - 0.02 * H), min(W - 1, xs.max() + 0.02 * W), min(H - 1, ys.max() + 0.02 * H)]
    core = cv2.erode(keep, ell(25)); core = keep if core.sum() < 200 else core
    cy, cx = np.nonzero(core); pts = []
    for q in (0.06, 0.2, 0.4, 0.65, 0.9):                                   # five clicks down the body (forehead to lap)
        y = np.quantile(cy, q); row = cx[np.abs(cy - y) < 6]
        if len(row): pts.append([float(np.median(row)), float(y), 1])
    return dict(frame=i, obj=1, points=pts, box=box)


def write_or(path, m):
    if os.path.exists(path): m = m | (cv2.imread(path, 0) > 127)
    cv2.imwrite(path, m.astype(np.uint8) * 255)


if not a.skip_sam2:
    import torch
    from sam2.build_sam import build_sam2_video_predictor
    dev = paths.device()
    pred = build_sam2_video_predictor(a.cfg, a.ckpt, device=dev)
    user = json.load(open(a.prompts)) if a.prompts else []
    for p in user: p["frame"] -= A
    objs = set()
    for f in os.listdir(SD):
        if f.startswith("obj"): shutil.rmtree(os.path.join(SD, f))
    for s, e in shots:
        ps = [dict(p) for p in user if s <= p["frame"] < e]
        if not a.no_auto:
            vp = vision_prompt(s)
            if vp is None: log(f"shot {s}-{e - 1}: the person matte found no person on its first frame")
            else:
                extra = [p for p in ps if p["obj"] == 1 and p["frame"] == s]
                for p in extra: vp["points"] += p["points"]; ps.remove(p)
                ps.insert(0, vp)
        if not ps: log(f"shot {s}-{e - 1}: no prompt, no SAM 2 mask"); continue
        last = {}                                                            # obj -> the last mask of the chunk before
        for c0 in range(s, e, a.chunk):
            c1 = min(e, c0 + a.chunk)
            tmp = tempfile.mkdtemp(prefix="sam2m_")
            for i in range(c0, c1):
                cv2.imwrite(f"{tmp}/{i - c0:05d}.jpg", cv2.imread(f"{FR}/{i:05d}.png"), [cv2.IMWRITE_JPEG_QUALITY, 95])
            groups = {}
            for p in ps:
                if c0 <= p["frame"] < c1: groups.setdefault(p["frame"], []).append(p)
            if c0 > s and last: groups.setdefault(c0, [])                    # the chunk starts from the masks of the chunk before
            for gf in sorted(groups):
                with torch.inference_mode():
                    st_ = pred.init_state(video_path=tmp, offload_video_to_cpu=True)
                    if gf == c0 and c0 > s:
                        for oid, m in last.items(): pred.add_new_mask(st_, frame_idx=0, obj_id=oid, mask=m)
                    for p in groups[gf]:
                        pts = np.array([q[:2] for q in p["points"]], np.float32) if p.get("points") else None
                        lab = np.array([q[2] if len(q) > 2 else 1 for q in p["points"]], np.int32) if p.get("points") else None
                        box = np.array(p["box"], np.float32) if p.get("box") else None
                        pred.add_new_points_or_box(st_, frame_idx=gf - c0, obj_id=p["obj"], points=pts, labels=lab, box=box)
                    runs = [(False, gf - c0)] + ([(True, gf - c0)] if gf > c0 else [])
                    for rev, start in runs:
                        for fi, ids, logits in pred.propagate_in_video(st_, start_frame_idx=start, reverse=rev):
                            lg = (logits[:, 0] > 0).cpu().numpy()
                            for j, oid in enumerate(ids):
                                os.makedirs(f"{SD}/obj{oid}", exist_ok=True); objs.add(oid)
                                write_or(f"{SD}/obj{oid}/m_{c0 + fi:05d}.png", lg[j])
                    pred.reset_state(st_); del st_
            shutil.rmtree(tmp)
            last = {}
            for oid in objs:
                p = f"{SD}/obj{oid}/m_{c1 - 1:05d}.png"
                if os.path.exists(p) and (cv2.imread(p, 0) > 127).sum() > 50: last[oid] = cv2.imread(p, 0) > 127
            log(f"shot {s}-{e - 1}: SAM 2 frames {c0}-{c1 - 1} done ({len(groups)} prompt frame(s), objects {sorted(objs)})")
    for i in range(N):
        u = np.zeros((H, W), bool)
        for oid in objs:
            p = f"{SD}/obj{oid}/m_{i:05d}.png"
            if os.path.exists(p): u |= cv2.imread(p, 0) > 127
        cv2.imwrite(f"{SD}/union/m_{i:05d}.png", u.astype(np.uint8) * 255)


# ---------- 4 matte
def sam(i):
    S = (cv2.imread(f"{SD}/union/m_{i:05d}.png", 0) > 127).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(1 - S)
    for j in range(1, n):
        x, y, w, h, ar = st[j]
        if ar < 0.015 * H * W and x > 0 and y > 0 and x + w < W and y + h < H: S[lab == j] = 1
    n, lab, st, _ = cv2.connectedComponentsWithStats(S)
    for j in range(1, n):
        if st[j, cv2.CC_STAT_AREA] < 300: S[lab == j] = 0
    if not a.keep_edge_pieces:
        # a piece of S not joined to the main shape that touches the frame edge = SAM 2 took a piece of the room (in one test the body
        # object took a pale cushion in the bottom-left corner). Out, unless an extra object (obj 2+: an ear, a clicked hand) holds it.
        n, lab, st, _ = cv2.connectedComponentsWithStats(S)
        if n > 2:
            main = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA])); extra = np.zeros((H, W), bool)
            for f in os.listdir(SD):
                if f.startswith("obj") and f != "obj1" and os.path.exists(f"{SD}/{f}/m_{i:05d}.png"): extra |= cv2.imread(f"{SD}/{f}/m_{i:05d}.png", 0) > 127
            for j in range(1, n):
                x, y, w, h, ar = st[j]
                if j != main and (x == 0 or y == 0 or x + w >= W or y + h >= H) and not (extra & (lab == j)).any(): S[lab == j] = 0
    return S


def guided(I, p, r, eps):
    box = lambda x: cv2.boxFilter(x, -1, (2 * r + 1, 2 * r + 1))
    mI = box(I); mp = box(p); cov = box(I * p[..., None]) - mI * mp[..., None]
    var = np.empty(I.shape[:2] + (3, 3), np.float32)
    for i in range(3):
        for j in range(3): var[..., i, j] = box(I[..., i] * I[..., j]) - mI[..., i] * mI[..., j]
    var += eps * np.eye(3, dtype=np.float32)
    aa = np.linalg.solve(var, cov[..., None])[..., 0]; b = mp - (aa * mI).sum(-1)
    return (box(aa) * I).sum(-1) + box(b)


starts = {s for s, _ in shots}
prev = {}
for i in range(N):
    I = frame(i); S = sam(i)
    core = cv2.erode(S, ell(a.rin)) > 0; band = (cv2.dilate(S, ell(a.rout)) > 0) & ~core
    if a.refine == "gf":
        g = np.clip(guided(I, cv2.GaussianBlur(S.astype(np.float32), (0, 0), 0.8), 4, 2e-4), 0, 1)
        al = np.where(core, 1.0, np.where(band, g, 0.0)).astype(np.float32)
        if prev.get("i") == i - 1 and i not in starts:
            still = band & (np.abs(I - prev["I"]).max(2) < 3 / 255)
            al[still] = 0.5 * al[still] + 0.5 * prev["a"][still]
        prev = dict(i=i, I=I, a=al)
    elif a.refine == "cf":
        from pymatting import estimate_alpha_cf
        tri = np.where(core, 1.0, np.where(band, 0.5, 0.0)); ys, xs = np.nonzero(band); P = 24
        y0, y1, x0, x1 = max(0, ys.min() - P), min(H, ys.max() + P + 1), max(0, xs.min() - P), min(W, xs.max() + P + 1)
        r = estimate_alpha_cf(I[y0:y1, x0:x1].astype(np.float64), tri[y0:y1, x0:x1]); al = tri.copy(); sub = band[y0:y1, x0:x1]
        al[y0:y1, x0:x1][sub] = r[sub]
    elif a.refine.startswith("alpha:"):
        X = cv2.imread(f"{a.refine[6:]}/matte_{i:05d}.png", 0).astype(np.float32) / 255
        al = np.where(core, 1.0, np.where(band, X, 0.0))
    else:
        al = cv2.GaussianBlur(S.astype(np.float32), (0, 0), 1.0)
    cv2.imwrite(f"{MD}/matte_{i:05d}.png", (np.clip(al, 0, 1) * 255 + 0.5).astype(np.uint8))
    if i % 50 == 0: log(f"matte {i}/{N} ({a.refine})")

# ---------- 5 cut fix
small = lambda i: cv2.resize(cv2.imread(f"{MD}/matte_{i:05d}.png", 0), (W // 4, H // 4)) > 128
iou = lambda x, y: (x & y).sum() / max(1, (x | y).sum())
fixed = []
for k in sorted(starts - {0}):
    if k + 1 >= N: continue
    back, ahead = iou(small(k - 1), small(k)), iou(small(k), small(k + 1))
    if ahead < 0.93 or back > ahead + 0.01:
        shutil.copyfile(f"{MD}/matte_{k + 1:05d}.png", f"{MD}/matte_{k:05d}.png"); fixed.append(k + A)
log(f"cut fix: {len(fixed)} cut frame(s) copied from the frame after {fixed}")

# ---------- 6 hole fill
# An older version counted the bottom edge and the lower sides of the frame as the body (an RVM matte runs off them). With SAM 2 masks
# that filled a patch of floor in the bottom-left corner (the LEAK check caught it). Here a hole = a region under 0.95 that the person's
# alpha FULLY encloses (it touches no frame edge). It is filled when it is small (< --fill-area px: a see-through earring hole) or grey
# (mean alpha >= 0.08: a lost hand). A bigger clear gap (between an arm and the body, between a raised finger and the face) stays: it is
# the real room.
from scipy import ndimage
nf = 0
for i in range(N):
    p = f"{MD}/matte_{i:05d}.png"; m = cv2.imread(p, 0); fg = m >= 242
    holes = ndimage.binary_fill_holes(fg) & ~fg
    if holes.any():
        lab, k = ndimage.label(holes)
        idx = np.arange(1, k + 1); area = ndimage.sum(np.ones_like(m), lab, idx); mean = ndimage.mean(m.astype(np.float32) / 255, lab, idx)
        keep = idx[(area < a.fill_area) | (mean >= 0.08)]
        if len(keep):
            fill = ndimage.binary_dilation(np.isin(lab, keep), iterations=2) & (m < 255); m = m.copy(); m[fill] = 255
            cv2.imwrite(p, m); nf += 1
log(f"hole fill: {nf} of {N} frames had a hole filled")

# ---------- 7 cut-out
if a.webm:
    from pymatting import estimate_foreground_ml
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-framerate", f"{FPS:.6f}", "-i", "-",
                            "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "20", "-deadline", "good", "-cpu-used", "4", "-row-mt", "1",
                            "-auto-alt-ref", "0", a.webm], stdin=subprocess.PIPE)
    for i in range(N):
        I = frame(i); al = cv2.imread(f"{MD}/matte_{i:05d}.png", 0).astype(np.float32) / 255
        F = estimate_foreground_ml(I.astype(np.float64), al.astype(np.float64)).astype(np.float32)
        num = cv2.GaussianBlur(F * al[..., None], (0, 0), 6); den = cv2.GaussianBlur(al, (0, 0), 6)[..., None]
        F = np.where(al[..., None] > 0.02, F, num / np.maximum(den, 1e-4))
        enc.stdin.write(np.dstack([np.clip(F, 0, 1) * 255 + 0.5, al * 255 + 0.5]).astype(np.uint8).tobytes())
        if i % 50 == 0: log(f"webm {i}/{N}")
    enc.stdin.close(); enc.wait(); log("cut-out ->", a.webm)

# ---------- 8 checks
bgc = np.array([float(x) for x in a.check_bg.split(",")], np.float32) / 255
chk = sorted(set(list(range(min(15, N))) + list(range(15, N, 2)) + list(range(max(0, N - 3), N))))
areas = [int((cv2.imread(f"{SD}/union/m_{i:05d}.png", 0) > 127).sum()) for i in range(N)]
flags, tiles = [], []
for i in chk:
    al = cv2.imread(f"{MD}/matte_{i:05d}.png", 0); I = frame(i)
    b = (al > 127).astype(np.uint8); n, lab, st, _ = cv2.connectedComponentsWithStats(b)
    boxes = []
    if n > 1:
        main = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        for j in range(1, n):
            x, y, w, h, ar = st[j]
            if j != main and ar >= 450 and (x == 0 or y == 0 or x + w >= W or y + h >= H):
                flags.append(f"LEAK f{i + A}: {ar} px at {x},{y}"); boxes.append((x, y, w, h))
    sh = next(se for se in shots if se[0] <= i < se[1]); nb = [areas[j] for j in range(max(sh[0], i - 5), min(sh[1], i + 6)) if j != i]
    if nb and areas[i] < 0.8 * np.median(nb): flags.append(f"DROP f{i + A}: SAM 2 area {areas[i]} vs median {int(np.median(nb))}")
    c = (I * (al[..., None] / 255.0) + bgc * (1 - al[..., None] / 255.0)) * 255
    c = cv2.cvtColor(c.astype(np.uint8), cv2.COLOR_RGB2BGR)
    for x, y, w, h in boxes: cv2.rectangle(c, (x, y), (x + w, y + h), (0, 0, 255), 6)
    t = cv2.resize(c, (W // 6, H // 6)); cv2.putText(t, str(i + A), (4, 18), 0, 0.5, (0, 0, 255), 1); tiles.append(t)
cols = 12; rows = [np.hstack(tiles[r:r + cols] + [np.zeros_like(tiles[0])] * (cols - len(tiles[r:r + cols]))) for r in range(0, len(tiles), cols)]
cv2.imwrite(os.path.join(a.out, "check_sheet.jpg"), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])
acc = [0.0, 0, 0.0, 0]; pa = pI = None; e12 = ell(12)
for i in range(N):
    al = cv2.imread(f"{MD}/matte_{i:05d}.png", 0).astype(np.float32) / 255; I = frame(i)
    S = (cv2.imread(f"{SD}/union/m_{i:05d}.png", 0) > 127).astype(np.uint8)
    band = (cv2.dilate(S, e12) > 0) & (cv2.erode(S, e12) == 0)
    if pa is not None and i not in starts:
        d = np.abs(al - pa); still = band & (np.abs(I - pI).max(2) < 4 / 255)
        acc[0] += d[band].sum(); acc[1] += band.sum(); acc[2] += d[still].sum(); acc[3] += still.sum()
    pa, pI = al, I
res = dict(video=a.video, start=A, end=B, fps=FPS, shots=[[s + A, e + A] for s, e in shots], refine=a.refine, cut_fix=fixed, hole_fill_frames=nf,
           edge_flicker=round(acc[0] / max(1, acc[1]), 5), still_edge_flicker=round(acc[2] / max(1, acc[3]), 5), flags=flags)
json.dump(res, open(os.path.join(a.out, "check.json"), "w"), indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))   # numpy numbers -> plain numbers
log(f"checks: {len(chk)} frames, {len(flags)} flag(s); edge flicker {res['edge_flicker']}, on still pixels {res['still_edge_flicker']}")
for f in flags[:20]: print("  ", f)
if a.strict and flags: sys.exit(1)
