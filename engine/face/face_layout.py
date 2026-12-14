"""face_layout.py FACES.json --shots SHOTS --target X,Y (--face-h PX | --scale S) [options] --out LAYOUT.json
THE LAYOUT ASK: "which scale and offset put this person's face centre at (X, Y) on the canvas, with the face height PX, in each shot?"
It replaces hand-set numbers such as VA = {s: 1.3, x: -188, y: 168} in a Remotion composition.

A reframe that keeps the face at a target point (smoothed with a Gaussian over time; one zoom that keeps the frame covered). It writes
NUMBERS for the layout (Remotion), not a video; it works per shot and never smooths across a cut; it can hold one transform for a
shot or follow the face; it keeps a given canvas region covered and the face inside a safe box.

THE TRANSFORM (facelib.py): the source video is drawn at left = x, top = y, width = s * W, height = s * H.
In CSS terms: position absolute, left x px, top y px, width s*W px, height s*H px (or transform: translate(x px, y px) scale(s) with
transform-origin 0 0).

INPUTS
  FACES.json          from face_track.py (use the same detector for every layout of a video: the two detectors' face heights differ).
  --shots             "0-71,100-151" (frames, end included) or a JSON file (facelib.parse_shots: [[a, b], ...], {"cuts": [...]}, or seconds).
  --target X,Y        the canvas point for the face anchor.
  --anchor            center (default) | chin | top (forehead). "chin" puts the chin on (X, Y): for text under the chin.
  --face-h PX         the face height on the canvas (the scale comes from the median face height in the shot), or --scale S.
  --canvas W,H        default 1080,1920.
  --cover x0,y0,x1,y1 the canvas region the video must fill (default: the whole canvas; "none" = no check). A split layout passes its panel.
  --safe x0,y0,x1,y1  the face (its box on EVERY frame of the shot) must stay inside it. Off by default.
  --mode hold         (default) one transform for the whole shot, from the median face of the shot. Between cuts nothing moves.
  --mode follow       a transform per frame that follows the face, smoothed over --smooth seconds (default 0.25; 0 = locked hard).
  --spec FILE         per-shot settings: [{"shots": "0-71", "target": [540, 1260], "face_h": 470, "anchor": "center", "cover": [...],
                      "safe": [...], "mode": "hold"}, ...]; a missing key takes the command-line value.
  --stills DIR VIDEO  a check picture per shot (the middle frame placed on the canvas, the target cross, the face box, the cover and safe boxes).

OUTPUT LAYOUT.json = {"canvas", "source", "fps", "shots": [{"start_f", "end_f" (exclusive), "start_s", "end_s", "mode", "target", "anchor",
  "s", "x", "y", "face_h_canvas", "check": {...}, "per_frame": [[f, s, x, y], ...] (follow mode only)}]}
"check" = where the face really lands on the canvas on every frame of the shot (median and worst distance from the target in px, the face
height range), "moved_px" (how far the cover or safe box moved it from the target), "scale_raised", "face_cut_px" (0 = the face stays in the
safe box on every frame).

Licences: no model here (it reads face_track.py output); numpy BSD, OpenCV Apache-2.0 for the stills.
Run: ee layout faces.json --shots 0-71 --target 540,1260 --face-h 470 --cover 0,1264,1080,1920 --out layout.json
"""
import argparse, json, math, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facelib as FL


def anchor_xy(sf, anchor, k=None):
    m = sf["med"]
    if anchor == "chin": dy = m["chin_y"] - m["cy"]
    elif anchor == "top": dy = m["top_y"] - m["cy"]
    else: dy = 0.0
    if k is None: return m["cx"], m["cy"] + dy
    return sf["cx_s"][k], sf["cy_s"][k] + dy


def layout_shot(track, a, b, o, W, H, fps):
    sf = FL.shot_face(track, a, b)
    if sf is None:
        return dict(start_f=a, end_f=b, start_s=round(a / fps, 4), end_s=round(b / fps, 4), error="no face on most frames of this shot")
    cover = None if o["cover"] == "none" else (o["cover"] or [0, 0, o["canvas"][0], o["canvas"][1]])
    fx, fy = anchor_xy(sf, o["anchor"])
    t = FL.place(fx, fy, sf["med"]["h"], o["target"], (W, H), face_h=o.get("face_h"), scale=o.get("scale"), cover=cover, safe=o.get("safe"),
                 extent=sf["extent"])
    out = dict(start_f=a, end_f=b, start_s=round(a / fps, 4), end_s=round(b / fps, 4), mode=o["mode"], target=o["target"], anchor=o["anchor"],
               s=t["s"], x=t["x"], y=t["y"], face_h_canvas=round(t["s"] * sf["med"]["h"], 1), face_found=f'{sf["found"]}/{sf["n"]}',
               moved_px=t["moved_px"], scale_raised=t["scale_raised"], face_cut_px=t["face_cut_px"])
    if o["mode"] == "follow":
        sf["cx_s"] = FL.gsmooth(sf["cx"], o["smooth"], fps); sf["cy_s"] = FL.gsmooth(sf["cy"], o["smooth"], fps)
        pf, cut = [], 0.0
        for k in range(b - a):
            ax, ay = anchor_xy(sf, o["anchor"], k)
            tk = FL.place(ax, ay, sf["med"]["h"], o["target"], (W, H), scale=t["s"], cover=cover)
            pf.append([a + k, tk["s"], tk["x"], tk["y"]])
        out["per_frame"] = pf
        xs = lambda k: pf[k][2]; ys = lambda k: pf[k][3]
    else:
        xs = lambda k: t["x"]; ys = lambda k: t["y"]
    # the check: where the raw (unsmoothed) face centre lands on every frame
    rows = track["rows"][a:b]; d, hh, cutw = [], [], 0.0
    for k, r in enumerate(rows):
        if not r.get("face"): continue
        s = t["s"]; px, py = xs(k) + s * r["cx"], ys(k) + s * r["cy"]
        if o["anchor"] == "chin": py = ys(k) + s * r["chin"][1]
        d.append(math.hypot(px - o["target"][0], py - o["target"][1])); hh.append(s * r["h"])
        if o.get("safe"):
            bx = [xs(k) + s * r["box"][0], ys(k) + s * min(r["box"][1], r["top"][1]), xs(k) + s * (r["box"][0] + r["box"][2]),
                  ys(k) + s * max(r["box"][1] + r["box"][3], r["chin"][1])]
            sb = o["safe"]; cutw = max(cutw, sb[0] - bx[0], bx[2] - sb[2], sb[1] - bx[1], bx[3] - sb[3])
    out["check"] = dict(anchor_off_target_px=dict(median=round(float(np.median(d)), 1), max=round(float(np.max(d)), 1)),
                        face_h_canvas=dict(min=round(min(hh), 1), median=round(float(np.median(hh)), 1), max=round(max(hh), 1)))
    if o.get("safe"): out["check"]["face_out_of_safe_px_worst_frame"] = round(max(0.0, cutw), 1)
    return out


def stills(lay, video, outdir, W, H, CW, CH):
    import cv2
    os.makedirs(outdir, exist_ok=True)
    cap = cv2.VideoCapture(video)
    for i, sh in enumerate(lay["shots"]):
        if "error" in sh: continue
        f = (sh["start_f"] + sh["end_f"]) // 2
        cap.set(cv2.CAP_PROP_POS_FRAMES, f); ok, fr = cap.read()
        if not ok: continue
        if sh.get("per_frame"): _, s, x, y = sh["per_frame"][f - sh["start_f"]]
        else: s, x, y = sh["s"], sh["x"], sh["y"]
        M = np.array([[s, 0, x], [0, s, y]], dtype=np.float32)
        c = cv2.warpAffine(fr, M, (CW, CH), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(40, 40, 40))
        r = TRACK["rows"][f]
        if r.get("face"):
            b = r["box"]; cv2.rectangle(c, (int(x + s * b[0]), int(y + s * b[1])), (int(x + s * (b[0] + b[2])), int(y + s * (b[1] + b[3]))), (0, 255, 255), 3)
            cv2.circle(c, (int(x + s * r["chin"][0]), int(y + s * r["chin"][1])), 9, (255, 0, 255), -1)
        cv2.drawMarker(c, (int(sh["target"][0]), int(sh["target"][1])), (0, 255, 0), cv2.MARKER_CROSS, 70, 4)
        for key, col in (("cover_box", (255, 128, 0)), ("safe_box", (0, 0, 255))):
            bb = sh.get(key)
            if bb: cv2.rectangle(c, (int(bb[0]), int(bb[1])), (int(bb[2]), int(bb[3])), col, 3)
        p = os.path.join(outdir, f"shot{i:02d}_f{f}.jpg"); cv2.imwrite(p, cv2.resize(c, (CW // 2, CH // 2)), [cv2.IMWRITE_JPEG_QUALITY, 85])
    cap.release()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("faces"); ap.add_argument("--shots"); ap.add_argument("--target"); ap.add_argument("--anchor", default="center", choices=["center", "chin", "top"])
    ap.add_argument("--face-h", type=float); ap.add_argument("--scale", type=float); ap.add_argument("--canvas", default="1080,1920")
    ap.add_argument("--cover"); ap.add_argument("--safe"); ap.add_argument("--mode", default="hold", choices=["hold", "follow"])
    ap.add_argument("--smooth", type=float, default=0.25); ap.add_argument("--spec"); ap.add_argument("--stills", nargs=2, metavar=("DIR", "VIDEO"))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    TRACK = FL.load_track(a.faces)
    W, H, fps, n = TRACK["width"], TRACK["height"], TRACK["fps"], len(TRACK["rows"])
    CW, CH = [int(v) for v in a.canvas.split(",")]
    base = dict(target=[float(v) for v in a.target.split(",")] if a.target else None, anchor=a.anchor, face_h=a.face_h, scale=a.scale,
                canvas=[CW, CH], cover="none" if a.cover == "none" else FL.parse_box(a.cover), safe=FL.parse_box(a.safe), mode=a.mode, smooth=a.smooth,
                shots=a.shots)
    specs = json.load(open(a.spec)) if a.spec else [{}]
    out = dict(canvas=[CW, CH], source=dict(video=TRACK["video"], width=W, height=H), fps=fps, backend=TRACK["backend"],
               transform="source drawn at left=x, top=y, width=s*W, height=s*H", shots=[])
    for sp in specs:
        o = {**base, **{k: v for k, v in sp.items()}}
        if not o["target"] or not o["shots"] or not (o.get("face_h") or o.get("scale")): sys.exit("each shot needs --shots, --target and --face-h or --scale")
        shots = FL.parse_shots(o["shots"], fps, n) if isinstance(o["shots"], str) else [tuple(s) for s in o["shots"]]
        for (s0, s1) in shots:
            r = layout_shot(TRACK, s0, min(s1, n), o, W, H, fps)
            r["cover_box"] = None if o["cover"] == "none" else (o["cover"] or [0, 0, CW, CH]); r["safe_box"] = o.get("safe")
            out["shots"].append(r)
    json.dump(out, open(a.out, "w"), indent=1)
    if a.stills: stills(out, a.stills[1], a.stills[0], W, H, CW, CH)
    for r in out["shots"]:
        if "error" in r: print(r["start_f"], r["end_f"], r["error"]); continue
        print(f'frames {r["start_f"]}-{r["end_f"] - 1}: s={r["s"]} x={r["x"]} y={r["y"]}  face h {r["face_h_canvas"]} px; anchor off target: median '
              f'{r["check"]["anchor_off_target_px"]["median"]} px, worst {r["check"]["anchor_off_target_px"]["max"]} px; moved {r["moved_px"]} px'
              + (" SCALE RAISED to cover" if r["scale_raised"] else "") + (f' FACE OUT OF SAFE BOX by {r["face_cut_px"]} px' if r["face_cut_px"] else ""))
