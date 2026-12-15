"""face_track.py VIDEO OUT.json [--backend mediapipe|yunet] [--pick main|biggest] [--step N] [--start F --end F]
THE FACE + CHIN ON EVERY FRAME of a video (raw footage, a cut, or a render).

Two detectors: the MediaPipe Face Landmarker (478 landmarks: the real chin and forehead) and YuNet (5 landmarks; chin = mouth + 0.7 x eye
distance). Any frame size; times in seconds AND frames at the file's real frame rate; the face height "h"; and a "biggest" pick for edited
videos with punch-ins.

Licences: MediaPipe Face Landmarker (code + model) Apache-2.0; YuNet MIT; OpenCV Apache-2.0. All commercial-safe.
Needs: mediapipe, opencv-contrib, numpy, scipy (the Editing Engine Python has them).

--pick main (default): the main person's usual face only (faces in pictures, phones and cards are dropped; see facelib.pick_her).
  "her" is an older name for "main" and still works.
--pick biggest: the biggest face of each frame (an edited reference video, where the face size changes from shot to shot).
--step N: detect on every Nth frame only, and fill the frames between by straight lines ("interp": true on those rows). Default 1.

OUT.json = {"video", "fps", "width", "height", "frames", "backend", "licence", "pick", "usual": {cx, cy, h},
            "rows": [{"f", "t", "face": true, "box": [x, y, w, h], "cx", "cy", "h", "chin": [x, y], "top": [x, y], "mouth": [x, y], "iod", "score"}
                     | {"f", "t", "face": false}]}
All numbers are source pixels. "h" = the face height (see facelib.py: mediapipe = forehead top to chin; yunet = YuNet's box height).

Run: ee faces base.mp4 faces.json
"""
import argparse, json, os, sys, time
import cv2, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facelib as FL

ap = argparse.ArgumentParser()
ap.add_argument("video"); ap.add_argument("out")
ap.add_argument("--backend", default="mediapipe", choices=["mediapipe", "yunet"])
ap.add_argument("--pick", default="main", choices=["main", "biggest", "her"],
                help="main = the main person's usual face (default); biggest = the biggest face of each frame; her = an old name for main")
ap.add_argument("--step", type=int, default=1)
ap.add_argument("--start", type=int, default=0); ap.add_argument("--end", type=int, default=None)
a = ap.parse_args()

cap = cv2.VideoCapture(a.video)
W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
det = FL.detector(a.backend, W, H, fps)
t0 = time.time(); faces = []; i = 0
if a.start: cap.set(cv2.CAP_PROP_POS_FRAMES, a.start); i = a.start
while True:
    ok, fr = cap.read()
    if not ok or (a.end is not None and i >= a.end): break
    faces.append(det.detect(fr, i) if (i - a.start) % a.step == 0 else None)
    i += 1
cap.release()
n = len(faces)
her, usual = FL.pick_her([f or [] for f in faces], "her" if a.pick == "main" else a.pick)   # facelib.pick_her names the main-person mode "her"
rows = []
for k in range(n):
    f = a.start + k
    r = her[k]
    if r is None: rows.append(dict(f=f, t=round(f / fps, 4), face=False)); continue
    rnd = lambda v: [round(float(x), 1) for x in v]
    rows.append(dict(f=f, t=round(f / fps, 4), face=True, box=rnd(r["box"]), cx=round(r["cx"], 1), cy=round(r["cy"], 1), h=round(r["h"], 1),
                     chin=rnd(r["chin"]), top=rnd(r["top"]), mouth=rnd(r["mouth"]), iod=round(r["iod"], 1), score=round(r["score"], 3)))
if a.step > 1:   # fill the skipped frames by straight lines between the detected ones (only between two frames with a face)
    keys = [k for k in range(n) if faces[k] is not None and rows[k]["face"]]
    for k0, k1 in zip(keys, keys[1:]):
        for k in range(k0 + 1, k1):
            u = (k - k0) / (k1 - k0); A, B = rows[k0], rows[k1]
            mix = lambda p, q: [round(p[j] + u * (q[j] - p[j]), 1) for j in range(len(p))] if isinstance(p, list) else round(p + u * (q - p), 1)
            rows[k] = dict(f=A["f"] + (k - k0), t=round((A["f"] + k - k0) / fps, 4), face=True, interp=True,
                           **{key: mix(A[key], B[key]) for key in ("box", "cx", "cy", "h", "chin", "top", "mouth", "iod", "score")})
out = dict(video=os.path.abspath(a.video), fps=fps, width=W, height=H, frames=n, start=a.start, backend=a.backend, licence=FL.LICENCES[a.backend],
           pick=a.pick, usual={k: round(v, 1) for k, v in (usual or {}).items()}, rows=rows)
json.dump(out, open(a.out, "w"))
found = sum(1 for r in rows if r["face"])
hs = sorted(r["h"] for r in rows if r["face"]); ch = sorted(r["chin"][1] for r in rows if r["face"])
print(json.dumps(dict(frames=n, with_face=found, seconds=round(time.time() - t0, 1), backend=a.backend, usual=out["usual"],
                      face_h=dict(min=hs[0], median=hs[len(hs) // 2], max=hs[-1]) if hs else None,
                      chin_y=dict(min=ch[0], median=ch[len(ch) // 2], max=ch[-1]) if ch else None, out=a.out)))
