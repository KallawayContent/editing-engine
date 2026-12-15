"""visionscan.py [--fast] [--no-text] [--no-faces] [--jobs N] (--list PATHS.txt | IMAGE ...)
THE TEXT + FACE READER OF THE QC TOOLS, on a Mac and on Windows. One JSON line per image, in the input order:
  {"file": ..., "w": W, "h": H,
   "text":   [{"s": "words", "conf": 0.98, "box": [x0, y0, x1, y1]}, ...],     pixels, origin top-left
   "faces":  [{"box": [x0, y0, x1, y1], "conf": 0.9, "yaw": 0.0, "roll": 0.0}, ...],
   "bodies": [{"box": [x0, y0, x1, y1], "conf": 0.8}, ...]}

Mac: Apple Vision (the program engine/bin/mac/visionscan, built from engine/qc/visionscan.swift; Apple Vision is part of macOS).
Windows (and a Mac without that program): RapidOCR (Apache-2.0, ONNX models inside the package) for the text, OpenCV YuNet (MIT,
engine/face/models/yunet.onnx) for the faces, and an upper-body box estimated from each face (Vision's upper-body detector has no
free equivalent here: the box = 3 face widths wide, from the face top to 2.6 face heights under the face).
ENGINE_OCR=python forces the Python reader on a Mac too (the tests use it to compare the two).
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import paths  # noqa: E402

MAC_BIN = os.path.join(paths.ENGINE, "bin", "mac", "visionscan")
SWIFT_SRC = os.path.join(paths.ENGINE, "qc", "visionscan.swift")
LOCAL_BIN = os.path.join(paths.LOCAL, "bin", "visionscan")


def mac_program():
    """The Apple Vision program, or None. Order: the one in the package, one built before, a new build with swiftc."""
    if not paths.IS_MAC or os.environ.get("ENGINE_OCR") == "python":
        return None
    for p in (MAC_BIN, LOCAL_BIN):
        if os.path.exists(p) and os.access(p, os.X_OK):
            return p
    try:
        os.makedirs(os.path.dirname(LOCAL_BIN), exist_ok=True)
        r = subprocess.run(["swiftc", "-O", "-o", LOCAL_BIN, SWIFT_SRC], capture_output=True, text=True)
        if r.returncode == 0:
            return LOCAL_BIN
    except OSError:
        pass
    return None


_OCR = None
_FACE = {}


def _rapid():
    global _OCR
    if _OCR is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError:
            from rapidocr import RapidOCR
        _OCR = RapidOCR()
    return _OCR


def _faces(img):
    import cv2
    h, w = img.shape[:2]
    det = _FACE.get((w, h))
    if det is None:
        det = cv2.FaceDetectorYN.create(os.path.join(paths.ENGINE, "face", "models", "yunet.onnx"), "", (w, h), 0.8, 0.3, 5000)
        _FACE[(w, h)] = det
    _, found = det.detect(img)
    out = []
    for f in (found if found is not None else []):
        x, y, fw, fh = [float(v) for v in f[:4]]
        rex, rey, lex, ley = f[4], f[5], f[6], f[7]
        roll = float(__import__("math").atan2(ley - rey, lex - rex))
        out.append({"box": [round(x), round(y), round(x + fw), round(y + fh)], "conf": round(float(f[14]), 4), "yaw": 0.0, "roll": round(roll, 4)})
    return out


def scan_python(path, do_text=True, do_faces=True):
    import cv2
    out = {"file": path}
    img = cv2.imread(path, cv2.IMREAD_COLOR)
    if img is None:
        out["error"] = "cannot read image"
        return out
    h, w = img.shape[:2]
    out["w"], out["h"] = w, h
    text = []
    if do_text:
        res = _rapid()(img)
        if hasattr(res, "txts"):        # rapidocr 3: an output object with boxes, txts, scores
            items = list(zip(res.boxes if res.boxes is not None else [], res.txts or [], res.scores or []))
        else:                           # rapidocr-onnxruntime 1.x: ([[box, text, score], ...], elapse)
            res = res[0] if isinstance(res, tuple) else res
            items = [(it[0], it[1], it[2]) for it in (res or [])]
        for box, s, conf in items:
            conf = float(conf)
            xs = [p[0] for p in box]; ys = [p[1] for p in box]
            text.append({"s": s, "conf": round(conf, 4), "box": [round(min(xs)), round(min(ys)), round(max(xs)), round(max(ys))]})
    faces, bodies = [], []
    if do_faces:
        faces = _faces(img)
        for f in faces:
            x0, y0, x1, y1 = f["box"]; fw, fh = x1 - x0, y1 - y0; cx = (x0 + x1) / 2
            bodies.append({"box": [round(max(0, cx - 1.5 * fw)), round(max(0, y0)), round(min(w, cx + 1.5 * fw)), round(min(h, y1 + 2.6 * fh))],
                           "conf": f["conf"]})
    out["text"], out["faces"], out["bodies"] = text, faces, bodies
    return out


def self_test():
    """Draw "EDITING ENGINE 2026" on a picture, read it back, and say which route read it (exit 1 if the words do not come back)."""
    import tempfile
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (900, 300), "white"); d = ImageDraw.Draw(im)
    font = None
    for f in ("Arial.ttf", "arial.ttf", "DejaVuSans.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf", "C:/Windows/Fonts/arial.ttf"):
        try:
            font = ImageFont.truetype(f, 90); break
        except OSError:
            continue
    d.text((40, 90), "EDITING ENGINE 2026", fill="black", font=font or ImageFont.load_default())
    p = os.path.join(tempfile.mkdtemp(), "ocr_test.png"); im.save(p)
    prog = mac_program()
    if prog:
        out = json.loads(subprocess.run([prog, "--no-faces", p], capture_output=True, text=True).stdout.splitlines()[0]); route = "Apple Vision"
    else:
        out = scan_python(p, True, False); route = "RapidOCR"
    words = " ".join(t["s"] for t in out.get("text", [])).upper()
    ok = "ENGINE" in words and "EDIT" in words
    print(f"{route}: read {words!r}")
    return 0 if ok else 1


def main(argv):
    if argv[:1] == ["--self-test"]:
        return self_test()
    fast = False; do_text = True; do_faces = True; files = []; jobs = None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--fast": fast = True
        elif a == "--no-text": do_text = False
        elif a == "--no-faces": do_faces = False
        elif a == "--jobs": i += 1; jobs = argv[i]
        elif a == "--list":
            i += 1
            with open(argv[i], encoding="utf-8") as f:
                files += [x for x in f.read().split("\n") if x]
        else: files.append(a)
        i += 1
    prog = mac_program()
    if prog:
        args = [prog] + (["--fast"] if fast else []) + ([] if do_text else ["--no-text"]) + ([] if do_faces else ["--no-faces"])
        args += (["--jobs", jobs] if jobs else []) + files
        r = subprocess.run(args, capture_output=True, text=True)
        sys.stdout.write(r.stdout)
        return r.returncode
    for p in files:
        sys.stdout.write(json.dumps(scan_python(p, do_text, do_faces)) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
