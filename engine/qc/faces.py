"""faces.py -- the face box of each frame of a render, for engine/qc/qc.py.

First choice: the engine's own face tracker, engine/face/face_track.py (MediaPipe Face Landmarker, Apache-2.0).
It runs with the same Python on the whole render (--pick biggest: an edited video changes the face size from shot to shot) and gives
a box from the forehead top to the chin. Fallback: the face boxes that engine/ocr/visionscan.py finds on the sampled frames
(Apple Vision on a Mac, YuNet on Windows; forehead to below the chin; qc.py takes 15 % off their bottom).
"""
import json, os, subprocess, sys

ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FACE_DIR = os.path.join(ENGINE, "face")
FACE_PY = sys.executable
FACE_TRACK = os.path.join(FACE_DIR, "face_track.py")


def engine_faces(render, out_json, step=1):
    """{frame: [x0, y0, x1, y1]} from engine/face, or None when that module is missing or fails."""
    if not os.path.exists(FACE_TRACK):
        return None
    if not os.path.exists(out_json) or os.path.getmtime(out_json) < os.path.getmtime(render):
        r = subprocess.run([FACE_PY, FACE_TRACK, render, out_json, "--pick", "biggest", "--step", str(step)],
                           capture_output=True, text=True)
        if r.returncode or not os.path.exists(out_json):
            return None
    return read_faces(out_json)


def read_faces(path):
    """engine/face rows -> {frame: [x0, y0, x1, y1]} (the frames with a face only)"""
    d = json.load(open(path))
    out = {}
    for r in d.get("rows", []):
        if r.get("face") and r.get("box"):
            x, y, w, h = r["box"]
            out[int(r["f"])] = [x, y, x + w, y + h]
    return out
