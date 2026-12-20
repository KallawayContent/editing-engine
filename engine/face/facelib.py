"""facelib.py -- the shared code of engine/face/ (face detection, the main person's face on every frame, the layout maths).

Two detectors (both free, both commercial-safe):
- "mediapipe" (default): Google MediaPipe Face Landmarker, 478 landmarks per face. Code + model: Apache-2.0.
  It gives the real chin (landmark 152) and the forehead top (landmark 10). Model file: models/face_landmarker.task
  (from storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/).
- "yunet": OpenCV Zoo YuNet (MIT licence), 5 landmarks per face. The chin is an estimate (mouth + 0.7 x eye distance).
  Model file: models/yunet.onnx (from the OpenCV Zoo, face_detection_yunet).
OpenCV itself: Apache-2.0. NumPy / SciPy: BSD.

THE FACE BOX (both detectors write the same fields, but the two boxes are not the same size: always use ONE detector for a layout):
- mediapipe: box = the tight box round the 478 landmarks (the forehead top to the chin, cheek to cheek). "h" = chin y - forehead y.
- yunet: box = YuNet's own box (about the brows to the chin). "h" = the box height.
- "cx", "cy" = the centre of the box. "chin" = [x, y]. "top" = [x, y] of the forehead (mediapipe) or the box top (yunet).

THE LAYOUT TRANSFORM (the same convention as the Remotion code that draws the person's video):
the source video (W x H) is drawn at left = x, top = y, width = s * W, height = s * H.
So a source point (px, py) lands at (x + s * px, y + s * py) on the canvas.
"""
import json, math, os, statistics, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); import paths  # noqa: E402  (face_detector_yn: the model from bytes, any path)
MODELS = os.path.join(HERE, "models")
LICENCES = {
    "mediapipe": "MediaPipe Face Landmarker: code + model Apache-2.0 (commercial use allowed)",
    "yunet": "OpenCV Zoo YuNet: MIT (commercial use allowed); OpenCV Apache-2.0",
}


# ---------------------------------------------------------------- detectors
class MediaPipeDetector:
    """VIDEO mode: the landmarker tracks the face from frame to frame (steadier than single images). Pass frames in order."""
    def __init__(self, w, h, fps, max_faces=3, image_mode=False):
        import mediapipe as mp
        from mediapipe.tasks import python as mpt
        from mediapipe.tasks.python import vision
        self.mp, self.W, self.H, self.fps = mp, w, h, fps
        mode = vision.RunningMode.IMAGE if image_mode else vision.RunningMode.VIDEO
        opts = vision.FaceLandmarkerOptions(base_options=mpt.BaseOptions(model_asset_buffer=open(os.path.join(MODELS, "face_landmarker.task"), "rb").read()),
                                            running_mode=mode, num_faces=max_faces, min_face_detection_confidence=0.5,
                                            min_face_presence_confidence=0.5, min_tracking_confidence=0.5)
        self.lm = vision.FaceLandmarker.create_from_options(opts)
        self.image_mode = image_mode

    def detect(self, bgr, i=0):
        import cv2
        img = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        r = self.lm.detect(img) if self.image_mode else self.lm.detect_for_video(img, int(round(i * 1000.0 / self.fps)))
        h, w = bgr.shape[:2]
        out = []
        for pts in r.face_landmarks:
            a = np.array([[p.x * w, p.y * h] for p in pts], dtype=np.float64)
            x0, y0 = a[:, 0].min(), a[:, 1].min(); x1, y1 = a[:, 0].max(), a[:, 1].max()
            chin, top = a[152], a[10]
            le, re_ = a[[33, 133]].mean(0), a[[362, 263]].mean(0)   # the eye corners -> eye centres
            mouth = a[[13, 14]].mean(0)
            out.append(dict(box=[x0, y0, x1 - x0, y1 - y0], cx=(x0 + x1) / 2, cy=(y0 + y1) / 2, h=float(chin[1] - top[1]),
                            chin=chin.tolist(), top=top.tolist(), mouth=mouth.tolist(), iod=float(np.hypot(*(re_ - le))), score=1.0))
        return out


class YuNetDetector:
    def __init__(self, w, h, fps=30, score=0.6):
        import cv2
        self.sc = min(1.0, 960 / max(w, h)); self.dw, self.dh = int(round(w * self.sc)), int(round(h * self.sc))
        self.det = paths.face_detector_yn(os.path.join(MODELS, "yunet.onnx"), (self.dw, self.dh), score, 0.3, 5000)   # from bytes: any path

    def detect(self, bgr, i=0):
        import cv2
        g = cv2.resize(bgr, (self.dw, self.dh)) if self.sc != 1.0 else bgr
        _, fs = self.det.detect(g)
        out = []
        for r in (fs if fs is not None else []):
            r = [float(v) / self.sc for v in r[:14]] + [float(r[14])]
            iod = math.hypot(r[6] - r[4], r[7] - r[5]); mx, my = (r[10] + r[12]) / 2, (r[11] + r[13]) / 2
            out.append(dict(box=r[:4], cx=r[0] + r[2] / 2, cy=r[1] + r[3] / 2, h=r[3], chin=[mx, my + 0.7 * iod], top=[r[0] + r[2] / 2, r[1]],
                            mouth=[mx, my], iod=iod, score=r[14]))
        return out


def detector(backend, w, h, fps=30.0, image_mode=False):
    if backend == "mediapipe": return MediaPipeDetector(w, h, fps, image_mode=image_mode)
    if backend == "yunet": return YuNetDetector(w, h, fps)
    raise SystemExit(f"unknown backend {backend} (mediapipe | yunet)")


# ---------------------------------------------------------------- the main person's face over a whole video
def pick_her(frames_faces, mode="her"):
    """frames_faces = [[face, ...] per frame]. mode "her" (the main person; face_track.py --pick main): pass 1 = the person's usual face
    (the median centre and size of the biggest face of each frame); pass 2 = on each frame, the face nearest to it with a similar size
    (0.6-1.6 x) and a centre within 1.2 x the usual face height; else None. It drops faces in pictures, phones and cards.
    mode "biggest" = the biggest face of each frame (for an edited video with punch-ins, where the face size changes from shot to shot)."""
    best = [max(fs, key=lambda q: q["h"]) for fs in frames_faces if fs]
    if not best: return [None] * len(frames_faces), None
    mx = statistics.median(q["cx"] for q in best); my = statistics.median(q["cy"] for q in best); mh = statistics.median(q["h"] for q in best)
    if mode == "biggest":
        return [max(fs, key=lambda q: q["h"]) if fs else None for fs in frames_faces], dict(cx=mx, cy=my, h=mh)
    her = []
    for fs in frames_faces:
        ok = [q for q in fs if 0.6 * mh <= q["h"] <= 1.6 * mh and math.hypot(q["cx"] - mx, q["cy"] - my) <= 1.2 * mh]
        her.append(min(ok, key=lambda q: math.hypot(q["cx"] - mx, q["cy"] - my)) if ok else None)
    return her, dict(cx=mx, cy=my, h=mh)


def load_track(path):
    d = json.load(open(path))
    return d


def series(track, a, b, key):
    """The values of one key ("cx", "cy", "h", "chin_y" ...) on frames a..b-1, NaN where no face."""
    out = []
    for r in track["rows"][a:b]:
        if not r.get("face"): out.append(np.nan); continue
        out.append(r["chin"][1] if key == "chin_y" else r["top"][1] if key == "top_y" else r[key])
    return np.array(out, dtype=np.float64)


def fill(v):
    v = np.asarray(v, dtype=np.float64); good = ~np.isnan(v)
    if not good.any(): return v
    idx = np.arange(len(v)); return np.interp(idx, idx[good], v[good])


def gsmooth(v, seconds, fps):
    """A Gaussian over time; the ends are padded with the edge value, so it never reaches past a shot."""
    if seconds <= 0 or len(v) < 3: return v
    s = seconds * fps / 2.0; r = int(3 * s) + 1; k = np.exp(-0.5 * (np.arange(-r, r + 1) / s) ** 2); k /= k.sum()
    return np.convolve(np.pad(v, r, mode="edge"), k, mode="valid")


def shot_face(track, a, b):
    """The face of a shot (frames a..b-1): per-frame arrays (gaps filled) + the medians + the extent (the box that holds the face on
    every frame of the shot). None when the face is on fewer than 30 % of the frames."""
    cx, cy, h = series(track, a, b, "cx"), series(track, a, b, "cy"), series(track, a, b, "h")
    found = int(np.sum(~np.isnan(cx)))
    if found < max(1, 0.3 * (b - a)): return None
    rows = [r for r in track["rows"][a:b] if r.get("face")]
    x0 = min(r["box"][0] for r in rows); y0 = min(min(r["box"][1], r["top"][1]) for r in rows)
    x1 = max(r["box"][0] + r["box"][2] for r in rows); y1 = max(max(r["box"][1] + r["box"][3], r["chin"][1]) for r in rows)
    return dict(cx=fill(cx), cy=fill(cy), h=fill(h), found=found, n=b - a,
                med=dict(cx=float(np.nanmedian(cx)), cy=float(np.nanmedian(cy)), h=float(np.nanmedian(h)),
                         chin_y=float(np.nanmedian(series(track, a, b, "chin_y"))), top_y=float(np.nanmedian(series(track, a, b, "top_y")))),
                extent=[x0, y0, x1, y1])


# ---------------------------------------------------------------- the layout maths
def place(fx, fy, fh, target, src_wh, face_h=None, scale=None, cover=None, safe=None, extent=None):
    """The transform (s, x, y) that puts the face centre (fx, fy) of the source at target = (tx, ty), with the face height face_h on the canvas
    (or the fixed scale). Then two checks, in this order:
    1. cover = [x0, y0, x1, y1] on the canvas that the video must fill (no black edge there). The scale rises to the smallest that can fill it;
       the offset is clamped. 2. safe = [x0, y0, x1, y1] on the canvas that must hold the face EXTENT (source box, all frames of the shot);
       the offset moves the least it can to keep it inside. When both cannot hold, cover wins and "face_cut" reports by how many px.
    Returns dict(s, x, y, moved_px, scale_raised, face_cut_px)."""
    W, H = src_wh
    s = float(scale) if scale else float(face_h) / fh
    raised = False
    if cover:
        need = max((cover[2] - cover[0]) / W, (cover[3] - cover[1]) / H)
        if s < need: s, raised = need, True
    x, y = target[0] - s * fx, target[1] - s * fy
    x0, y0 = x, y
    lo_x, hi_x, lo_y, hi_y = -1e9, 1e9, -1e9, 1e9
    if cover:   # x <= cover x0 and x + s W >= cover x1
        lo_x, hi_x = cover[2] - s * W, cover[0]; lo_y, hi_y = cover[3] - s * H, cover[1]
    if safe and extent:   # the face extent on the canvas inside the safe box
        ex0, ey0, ex1, ey1 = extent
        sx = [safe[0] - s * ex0, safe[2] - s * ex1]   # x >= safe x0 - s*ex0 and x <= safe x1 - s*ex1
        sy = [safe[1] - s * ey0, safe[3] - s * ey1]
        if sx[0] <= sx[1]: x = min(max(x, sx[0]), sx[1])
        else: x = (sx[0] + sx[1]) / 2   # the face is wider than the safe box at this scale
        if sy[0] <= sy[1]: y = min(max(y, sy[0]), sy[1])
        else: y = (sy[0] + sy[1]) / 2
    x, y = min(max(x, lo_x), hi_x), min(max(y, lo_y), hi_y)
    cut = 0.0
    if safe and extent:
        ex0, ey0, ex1, ey1 = [x + s * extent[0], y + s * extent[1], x + s * extent[2], y + s * extent[3]]
        cut = max(0.0, safe[0] - ex0, ex1 - safe[2], safe[1] - ey0, ey1 - safe[3])
    return dict(s=round(s, 4), x=round(x, 1), y=round(y, 1), moved_px=round(math.hypot(x - x0, y - y0), 1), scale_raised=raised, face_cut_px=round(cut, 1))


def on_canvas(t, px, py):
    return t["x"] + t["s"] * px, t["y"] + t["s"] * py


def parse_box(s):
    return [float(v) for v in s.split(",")] if s else None


def parse_shots(arg, fps, nframes):
    """Shots from "0-71,100-151" (frames, end inclusive) or a JSON file: a list of [start_f, end_f] (end exclusive), or of
    {"start_f"/"end_f"} or {"start"/"end"} (seconds), or {"cuts": [frames ...]} (shots between the cuts, to the end of the video).
    Returns [(a, b)] with b exclusive."""
    if os.path.exists(arg):
        d = json.load(open(arg))
        if isinstance(d, dict) and "cuts" in d:
            c = sorted(set([0] + [int(v) for v in d["cuts"]] + [nframes]))
            return [(c[i], c[i + 1]) for i in range(len(c) - 1) if c[i + 1] > c[i]]
        if isinstance(d, dict) and "shots" in d: d = d["shots"]
        out = []
        for s in d:
            if isinstance(s, (list, tuple)): out.append((int(s[0]), int(s[1])))
            elif "start_f" in s: out.append((int(s["start_f"]), int(s["end_f"])))
            else: out.append((int(round(s["start"] * fps)), int(round(s["end"] * fps))))
        return out
    out = []
    for part in arg.split(","):
        a, b = part.split("-"); out.append((int(a), int(b) + 1))
    return out
