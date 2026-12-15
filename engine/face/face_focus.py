"""face_focus.py FILE [--in SEC] [--dur SEC] [--card W,H] [--backend mediapipe|yunet] [--n 9]
THE CROP POINT THAT CENTRES A FACE IN A CARD (a picture or a B-roll clip shown in a smaller box, CSS object-fit: cover).

A detector on up to 9 frames between SRC_IN and SRC_IN + DUR gives the median centre of the biggest face (None when most frames have no
face; tiny faces (< 0.2 % of the frame) are ignored). MediaPipe (default) or YuNet; the output adds the face box and the CSS object-position
that puts the face in the middle of a card of a given size (clamped at the edges).

OUTPUT (JSON on stdout): {"file", "frames_checked", "frames_with_face", "focus": [fx, fy] (fractions of the source, or null),
  "box": [cx, cy, w, h] (fractions, the median), "card": [W, H], "object_position": "P% Q%" (for object-fit: cover; null without --card),
  "face_centre_in_card": [x, y] (px, where the face lands after the clamp), "centred": true/false (false = the clamp stopped it at an edge)}

Licences: MediaPipe Face Landmarker Apache-2.0; YuNet MIT; OpenCV Apache-2.0.
Run: ee engine/face/face_focus.py picture.jpg --card 600,600   (from the Editing Engine folder)
"""
import argparse, json, os, statistics, sys
import cv2, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facelib as FL

IMG = (".jpg", ".jpeg", ".png", ".webp")


def frames(path, src_in=0.0, dur=None, n=9):
    if path.lower().endswith(IMG):
        f = cv2.imread(path)
        if f is None:
            from PIL import Image
            f = cv2.cvtColor(np.array(Image.open(path).convert("RGB")), cv2.COLOR_RGB2BGR)
        return [f]
    cap = cv2.VideoCapture(path); fps = cap.get(cv2.CAP_PROP_FPS) or 30.0; total = cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps
    dur = min(dur or total, max(0.1, total - src_in)); out = []
    for k in range(n):
        cap.set(cv2.CAP_PROP_POS_MSEC, 1000 * (src_in + dur * (k + 0.5) / n))
        ok, f = cap.read()
        if ok: out.append(f)
    cap.release()
    return out


def face_box(path, src_in=0.0, dur=None, backend="mediapipe", n=9):
    fs = frames(path, src_in, dur, n)
    if not fs: return None, 0, 0
    h, w = fs[0].shape[:2]
    det = FL.detector(backend, w, h, image_mode=True)
    bs = []
    for f in fs:
        faces = det.detect(f)
        if not faces: continue
        q = max(faces, key=lambda r: r["box"][2] * r["box"][3])
        if q["box"][2] * q["box"][3] < 0.002 * w * h: continue   # a tiny face far away: not worth a crop
        bs.append((q["cx"] / w, q["cy"] / h, q["box"][2] / w, q["box"][3] / h))
    if len(bs) < max(1, len(fs) // 2): return None, len(fs), len(bs)
    return tuple(round(statistics.median(b[i] for b in bs), 4) for i in range(4)), len(fs), len(bs)


def object_position(u, v, iw, ih, cw, ch):
    """object-fit: cover; the p that puts the source point (u, v) (fractions) in the middle of the card, clamped to 0..100 %."""
    k = max(cw / iw, ch / ih); DW, DH = k * iw, k * ih
    def one(t, D, C):
        if abs(C - D) < 1e-6: return 0.5
        return min(1.0, max(0.0, (C / 2 - t * D) / (C - D)))
    p, q = one(u, DW, cw), one(v, DH, ch)
    fx, fy = (cw - DW) * p + u * DW, (ch - DH) * q + v * DH
    return p, q, (round(fx, 1), round(fy, 1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("file"); ap.add_argument("--in", dest="src_in", type=float, default=0.0); ap.add_argument("--dur", type=float)
    ap.add_argument("--card"); ap.add_argument("--backend", default="mediapipe", choices=["mediapipe", "yunet"]); ap.add_argument("--n", type=int, default=9)
    a = ap.parse_args()
    b, nf, nb = face_box(a.file, a.src_in, a.dur, a.backend, a.n)
    out = dict(file=a.file, backend=a.backend, frames_checked=nf, frames_with_face=nb, focus=[b[0], b[1]] if b else None, box=list(b) if b else None)
    if a.card and b:
        cw, ch = [float(v) for v in a.card.split(",")]
        fs = frames(a.file, a.src_in, a.dur, 1); ih, iw = fs[0].shape[:2]
        p, q, fc = object_position(b[0], b[1], iw, ih, cw, ch)
        out.update(card=[cw, ch], object_position=f"{p * 100:.1f}% {q * 100:.1f}%", face_centre_in_card=list(fc),
                   centred=bool(abs(fc[0] - cw / 2) < 1 and abs(fc[1] - ch / 2) < 1))
    print(json.dumps(out))
