"""zoom_plan.py --faces FACES.json (--shots SHOTS | --find-cuts) (--pattern 1,1.2 | --zooms ZOOMS.json) [options] --out ZOOMPLAN.json
PUNCH-INS ON CUTS (fake camera angles from one camera), HOLDS BETWEEN THEM, AND A FACE THAT IS NEVER CUT OFF.

Two rules (first written as After Effects scripts; no After Effects here):
- SNAP: a zoom-in that falls inside a clip moves back to the START of that clip; a zoom-out moves to the cut nearest to it after its
  zoom-in; a key already on a cut stays; two keys on one cut: the later one wins. (A scale in or out starts at the beginning of a clip.)
- HOLD: between two zooms the scale HOLDS (no slow drift). The only move allowed inside a shot is a short one with a measured curve
  (a zoom-out of 1.0 s or less keeps its ease). Here: a shot may carry a measured move curve (from another tool, for example TAPIR);
  every other shot holds one transform.
New here: the face rule. At every zoom level the face (its box on EVERY frame of the shot, from engine/face/face_track.py) stays inside a
safe box, and the video always covers the canvas. When a level would cut the face or push it out of the safe box, the level of that shot is
lowered until it fits (reported as "reduced_from").

HOW THE FRAMING WORKS
- The BASE framing (level 1.0) = the source scaled to cover the canvas, one transform for the whole video (it does not re-centre at each cut,
  so a join with no visible jump stays invisible). --base-target / --base-face-h change it.
- A punch-in of level z = face height z x the base face height, with the face centre on the same canvas point as in the base framing
  (--anchor face) or on --target X,Y. One transform per segment = a run of shots at the same level with no visible jump between them.
- Cuts: --shots gives them (facelib.parse_shots formats, for example {"cuts": [228, 259, ...]}). Each cut gets "jump": true when the face
  jumps on it (a visible jump cut) and false for a join where the picture runs on. --find-cuts finds the jump cuts from the face track alone.
- --pattern 1,1.2: the levels in turn, changing only on JUMP cuts (a punch-in hides the jump; on a join it would make a new cut). Shots under
  --min-shot seconds keep the level before them. --every-cut changes on joins too.
- --zooms ZOOMS.json: [{"t": 3.2, "level": 1.25}, {"f": 300, "level": 1.0}, ...] = "from here, this level". Snapped to cuts by the
  SNAP rule.
- --moves MOVES.json: [{"start_f": 182, "from_level": 0.874, "to_level": 1.0, "progress": [0.04, 0.07, ...]}] = a measured move inside the
  shot that holds start_f: the scale follows the curve, frame by frame, with the face anchor kept on its target; the shot then holds to_level.

OUTPUT ZOOMPLAN.json = {"canvas", "source", "fps", "base": {s, x, y, face_h}, "safe", "shots": [{"i", "start_f", "end_f" (exclusive),
  "start_s", "end_s", "jump_in" (the cut into this shot is a jump), "level", "s", "x", "y", "face_h_canvas", "face_margin_px" (the smallest
  distance from the face box to the safe box edge over all frames; < 0 = cut), "reduced_from", "move": [[f, s, x, y], ...] for EVERY frame of the shot (only with a curve; s, x, y = its last frame)}],
  "changes": [frames where the transform changes], "checks": {...}, "warnings": [...]}
The transform = the facelib.py convention: the source drawn at left x, top y, width s*W, height s*H.

Licences: no model of its own (it reads engine/face output); numpy BSD.
Run: ee zoom --faces faces.json --shots cuts.json --pattern 1,1.2 --out zoomplan.json [--stills DIR VIDEO]
"""
import argparse, bisect, json, math, os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "face"))
import facelib as FL


# ------------------------------------------------------------------ cuts
def face_jump(track, f, w=2):
    """How much the face jumps across the cut before frame f: the change from the median of the w frames before to the w frames after,
    divided by the typical change between two frames next to each other around it. Big = a visible jump cut."""
    R = track["rows"]
    def med(a, b):
        rr = [r for r in R[max(0, a):b] if r.get("face")]
        if not rr: return None
        return np.median([[r["cx"], r["cy"], r["h"]] for r in rr], axis=0)
    p, q = med(f - w, f), med(f, f + w)
    if p is None or q is None: return None
    h = (p[2] + q[2]) / 2
    return float(np.hypot(q[0] - p[0], q[1] - p[1]) / h + abs(q[2] - p[2]) / h)


def find_cuts(track, thresh, min_gap=6):
    """Jump cuts from the face track alone: the frame-to-frame face change (centre + size, / face height) against a local median."""
    R = track["rows"]; n = len(R)
    d = np.zeros(n)
    for f in range(1, n):
        a, b = R[f - 1], R[f]
        if a.get("face") and b.get("face"):
            h = (a["h"] + b["h"]) / 2
            d[f] = math.hypot(b["cx"] - a["cx"], b["cy"] - a["cy"]) / h + abs(b["h"] - a["h"]) / h
    out = []
    for f in range(1, n):
        lo, hi = max(1, f - 15), min(n, f + 16)
        base = np.median(d[lo:hi]) + 1e-4
        if d[f] > thresh and d[f] > 4 * base and (not out or f - out[-1] >= min_gap): out.append(f)
    return out, d


# ------------------------------------------------------------------ snap (the SNAP rules)
def snap(requests, cuts, fps, base_level):
    """requests = [{"f" or "t", "level"}] -> [(cut_frame, level, original_frame)]."""
    reqs = sorted(((int(r["f"]) if "f" in r else int(round(r["t"] * fps)), float(r["level"])) for r in requests))
    out, last_in, level = [], -1, base_level
    for f, z in reqs:
        if f in cuts: nf = f
        elif z > level:                                    # zoom-in: back to the start of its clip
            nf = cuts[max(0, bisect.bisect_right(cuts, f) - 1)]
        else:                                              # zoom-out: the cut nearest to it after its zoom-in
            after = [c for c in cuts if c > last_in]
            nf = min(after, key=lambda c: abs(c - f)) if after else f
        if z > level: last_in = nf
        if out and out[-1][0] == nf: out.pop()             # two keys on one cut: the later one wins
        out.append((nf, z, f)); level = z
    return out


# ------------------------------------------------------------------ main
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--faces", required=True); ap.add_argument("--shots"); ap.add_argument("--find-cuts", action="store_true")
    ap.add_argument("--jump-thresh", type=float, default=0.075, help="face change / face height that counts as a jump cut")
    ap.add_argument("--pattern"); ap.add_argument("--zooms"); ap.add_argument("--moves")
    ap.add_argument("--min-shot", type=float, default=0.6); ap.add_argument("--every-cut", action="store_true")
    ap.add_argument("--canvas", default="1080,1920"); ap.add_argument("--safe", help="x0,y0,x1,y1 px; default 5 %% from the sides, 8 %% from the top, "
                    "78 %% down (the caption zone and the app UI below)")
    ap.add_argument("--anchor", default="face", choices=["face", "target"]); ap.add_argument("--target")
    ap.add_argument("--base-target"); ap.add_argument("--base-face-h", type=float)
    ap.add_argument("--head-margin", type=float, default=0.4, help="the hair above the face box, as a fraction of the face height (kept in the safe box too)")
    ap.add_argument("--max-level", type=float, default=2.5); ap.add_argument("--out", required=True)
    ap.add_argument("--stills", nargs=2, metavar=("DIR", "VIDEO"))
    a = ap.parse_args()

    T = FL.load_track(a.faces); W, H, fps = T["width"], T["height"], T["fps"]; n = len(T["rows"])
    CW, CH = [int(v) for v in a.canvas.split(",")]
    safe = FL.parse_box(a.safe) or [0.05 * CW, 0.08 * CH, 0.95 * CW, 0.78 * CH]
    cover = [0, 0, CW, CH]; warnings = []

    # cuts and shots
    if a.shots: shots = FL.parse_shots(a.shots, fps, n)
    elif a.find_cuts:
        cs, _ = find_cuts(T, a.jump_thresh); c = [0] + cs + [n]; shots = [(c[i], c[i + 1]) for i in range(len(c) - 1)]
    else: sys.exit("give --shots or --find-cuts")
    cuts = [s[0] for s in shots]
    jump = {s[0]: (s[0] == 0 or (lambda v: v is not None and v > a.jump_thresh)(face_jump(T, s[0]))) for s in shots}
    jscore = {s[0]: face_jump(T, s[0]) for s in shots[1:]}

    # the base framing: one transform for the whole video
    u = T["usual"]
    s0 = max(CW / W, CH / H)
    bt = [float(v) for v in a.base_target.split(",")] if a.base_target else None
    if bt or a.base_face_h:
        base = FL.place(u["cx"], u["cy"], u["h"], bt or (s0 * u["cx"] + (CW - s0 * W) / 2, s0 * u["cy"] + (CH - s0 * H) / 2), (W, H),
                        face_h=a.base_face_h or s0 * u["h"], cover=cover)
    else:
        base = dict(s=round(s0, 4), x=round((CW - s0 * W) / 2, 1), y=round((CH - s0 * H) / 2, 1))
    base_h = base["s"] * u["h"]
    anchor_pt = (base["x"] + base["s"] * u["cx"], base["y"] + base["s"] * u["cy"]) if a.anchor == "face" else tuple(float(v) for v in a.target.split(","))

    # the level of each shot
    levels = [1.0] * len(shots); snapped = []
    if a.pattern:
        pat = [float(v) for v in a.pattern.split(",")]; k = 0
        for i, (s, e) in enumerate(shots):
            if i and (jump[s] or a.every_cut) and (e - s) / fps >= a.min_shot: k += 1
            levels[i] = pat[k % len(pat)]
    elif a.zooms:
        snapped = snap(json.load(open(a.zooms)), cuts, fps, 1.0)
        for i, (s, e) in enumerate(shots):
            z = 1.0
            for (cf, lv, _) in snapped:
                if cf <= s: z = lv
            levels[i] = z

    moves = {int(m["start_f"]): m for m in (json.load(open(a.moves)) if a.moves else [])}

    def extent_margin(t, rows):
        """the smallest distance (px) from the face box to the safe box edge over the rows; < 0 = the face leaves the safe box"""
        m = 1e9
        for r in rows:
            if not r.get("face"): continue
            x0 = t["x"] + t["s"] * r["box"][0]; x1 = t["x"] + t["s"] * (r["box"][0] + r["box"][2])
            y0 = t["y"] + t["s"] * (min(r["box"][1], r["top"][1]) - a.head_margin * r["h"]); y1 = t["y"] + t["s"] * max(r["box"][1] + r["box"][3], r["chin"][1])
            m = min(m, x0 - safe[0], safe[2] - x1, y0 - safe[1], safe[3] - y1)
        return m

    # segments: consecutive shots at one level with no jump between them share one transform
    segs = []
    for i, (s, e) in enumerate(shots):
        has_move = lambda s0, e0: any(s0 <= m < e0 for m in moves)
        if segs and levels[i] == segs[-1]["level"] and not jump[s] and not has_move(s, e) and not has_move(segs[-1]["s"], segs[-1]["e"]): segs[-1]["shots"].append(i); segs[-1]["e"] = e
        else: segs.append(dict(level=levels[i], shots=[i], s=s, e=e))

    out_shots = [None] * len(shots)
    for g in segs:
        rows = T["rows"][g["s"]:g["e"]]
        z = g["level"]; reduced = None
        if abs(z - 1.0) < 1e-9 and not bt and not a.base_face_h:
            t = dict(s=base["s"], x=base["x"], y=base["y"])
        else:
            sf = FL.shot_face(T, g["s"], g["e"])
            if sf: sf["extent"][1] -= a.head_margin * sf["med"]["h"]
            if sf is None:
                warnings.append(f"frames {g['s']}-{g['e'] - 1}: no face on most frames; this segment keeps the base framing")
                t = dict(s=base["s"], x=base["x"], y=base["y"]); z = 1.0
            else:
                zz = min(z, a.max_level)
                while True:
                    t = FL.place(sf["med"]["cx"], sf["med"]["cy"], sf["med"]["h"], anchor_pt, (W, H), face_h=zz * base_h, cover=cover, safe=safe,
                                 extent=sf["extent"])
                    if extent_margin(t, rows) >= 0 or zz <= 1.0 + 1e-9: break
                    zz = max(1.0, round(zz - 0.01, 3))
                if zz < z - 1e-9: reduced = z; z = zz
        m = extent_margin(t, rows)
        if m < 0: warnings.append(f"frames {g['s']}-{g['e'] - 1} at level {z}: the face leaves the safe box by {-m:.0f} px even at the lowest level")
        for i in g["shots"]:
            s, e = shots[i]
            r = dict(i=i, start_f=s, end_f=e, start_s=round(s / fps, 4), end_s=round(e / fps, 4), jump_in=bool(jump[s]),
                     jump_score=round(jscore[s], 3) if jscore.get(s) is not None else None, level=round(z, 3), s=t["s"], x=t["x"], y=t["y"],
                     face_h_canvas=round(t["s"] * u["h"], 1), face_margin_px=round(m, 1))
            if reduced: r["reduced_from"] = reduced
            out_shots[i] = r

    # measured moves inside a shot
    for sf0, mv in moves.items():
        i = next((k for k, (s, e) in enumerate(shots) if s <= sf0 < e), None)
        if i is None: warnings.append(f"move at {sf0}: not in any shot"); continue
        s, e = shots[i]; sf = FL.shot_face(T, s, e); prog = mv["progress"]
        if sf is None: warnings.append(f"move at {sf0}: no face"); continue
        pf, worst = [], 1e9
        for f in range(s, e):              # the frames before start_f hold from_level; after the curve, to_level
            k = f - sf0; p = 0.0 if k < 0 else prog[min(k, len(prog) - 1)]
            lv = mv["from_level"] + (mv["to_level"] - mv["from_level"]) * p
            t = FL.place(sf["med"]["cx"], sf["med"]["cy"], sf["med"]["h"], anchor_pt, (W, H), face_h=lv * base_h, cover=cover)
            pf.append([f, t["s"], t["x"], t["y"]]); worst = min(worst, extent_margin(t, [T["rows"][f]]))
        out_shots[i]["move"] = pf; out_shots[i]["level"] = mv["to_level"]; out_shots[i]["move_face_margin_px"] = round(worst, 1)
        out_shots[i].update(s=pf[-1][1], x=pf[-1][2], y=pf[-1][3])
        if len(prog) / fps > 1.0 + 0.5 / fps: warnings.append(f"move at {sf0}: {len(prog) / fps:.2f} s long; the HOLD rule allows moves of 1.0 s or less")
        if worst < 0: warnings.append(f"move at {sf0}: the face leaves the safe box by {-worst:.0f} px on some frame")

    # checks: every transform change on a cut frame; every frame of every held shot keeps the face in the safe box
    changes, prev = [], None
    for r in out_shots:
        key = (r["s"], r["x"], r["y"]) if "move" not in r else tuple(r["move"][0][1:])
        if prev is not None and key != prev: changes.append(r["start_f"])
        prev = (r["s"], r["x"], r["y"])
    off_cut = [c for c in changes if c not in cuts]
    levels_used = sorted(set(r["level"] for r in out_shots))
    checks = dict(shots=len(out_shots), jump_cuts=sum(1 for r in out_shots[1:] if r["jump_in"]), joins=sum(1 for r in out_shots[1:] if not r["jump_in"]),
                  transform_changes=len(changes), changes_not_on_a_cut=off_cut, levels_used=levels_used,
                  shots_reduced=[r["i"] for r in out_shots if "reduced_from" in r],
                  worst_face_margin_px=min(r["face_margin_px"] for r in out_shots))
    out = dict(canvas=[CW, CH], source=dict(video=T["video"], width=W, height=H), fps=fps, backend=T["backend"],
               transform="source drawn at left=x, top=y, width=s*W, height=s*H", base=dict(**{k: base[k] for k in ("s", "x", "y")}, face_h=round(base_h, 1)),
               anchor=[round(v, 1) for v in anchor_pt], safe=safe, snapped=[dict(cut_f=c, level=z, asked_f=f) for c, z, f in snapped],
               shots=out_shots, changes=changes, checks=checks, warnings=warnings)
    json.dump(out, open(a.out, "w"), indent=1)

    if a.stills:
        import cv2
        os.makedirs(a.stills[0], exist_ok=True); cap = cv2.VideoCapture(a.stills[1]); tiles = []
        for r in out_shots:
            f = r["start_f"]; cap.set(cv2.CAP_PROP_POS_FRAMES, f); ok, fr = cap.read()
            if not ok: continue
            s, x, y = (r["move"][0][1:] if "move" in r else (r["s"], r["x"], r["y"]))
            c = cv2.warpAffine(fr, np.array([[s, 0, x], [0, s, y]], dtype=np.float32), (CW, CH), borderValue=(40, 40, 40))
            cv2.rectangle(c, (int(safe[0]), int(safe[1])), (int(safe[2]), int(safe[3])), (0, 0, 255), 4)
            rr = T["rows"][f]
            if rr.get("face"):
                b = rr["box"]; cv2.rectangle(c, (int(x + s * b[0]), int(y + s * b[1])), (int(x + s * (b[0] + b[2])), int(y + s * (b[1] + b[3]))), (0, 255, 255), 4)
            cv2.putText(c, f"f{f} L{r['level']}{' J' if r['jump_in'] else ''}", (30, 90), cv2.FONT_HERSHEY_SIMPLEX, 2.4, (255, 255, 255), 6)
            tiles.append(cv2.resize(c, (CW // 4, CH // 4)))
        cap.release()
        while len(tiles) % 8: tiles.append(np.zeros_like(tiles[0]))
        sheet = np.vstack([np.hstack(tiles[k:k + 8]) for k in range(0, len(tiles), 8)])
        cv2.imwrite(os.path.join(a.stills[0], "shots_sheet.jpg"), sheet, [cv2.IMWRITE_JPEG_QUALITY, 85])
    print(json.dumps(checks)); [print("WARNING:", w) for w in warnings]
