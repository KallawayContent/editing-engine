"""cut.py WORDS.json TAKES.json OUT_DIR [--lines L1,L2,...] [--max-pause 0.15] [--keep-mid 0.03] [--keep-end 0.05] [--head 0.03]
          [--min-piece 0.30] [--no-render] [--crf 20]
THE CUT: the chosen take of each line, joined, with the pauses out. Writes OUT_DIR/timeline.json, OUT_DIR/voice.wav and
OUT_DIR/rough_cut.mp4 (the speaker's cut alone, no text or pictures: the user watches it to pick the hook).

The rules (all measured on real takes; the numbers are the defaults):
1. Spans: the chosen take of each line. Neighbour lines spoken in one run (the next word, or one joining word such as "and" between them,
   under 1.5 s) are one span, so the cut never cuts inside running speech.
2. PAUSES OUT (the pause rule): every gap of --max-pause s (0.15) or more between two words of a span is
   cut down to about 0.06 s inside a sentence (--keep-mid 0.03 after the word + --head 0.03 before the next) and about 0.08 s at a
   sentence end (--keep-end 0.05 + --head 0.03). The cut between two spans gets the same small gap. That is what the viewer hears.
   The gap = from the word's TRUE end (transcribe.py: its soft ending, "-ing", the "s" of "hours", is in the word) to the next word's
   voice onset. A breath, a click or a rustle in the gap goes out with the silence (an older cutter kept a 1.3 s inhale after
   "completion." that then had to be cut by hand). A VOICED sound in the gap with no word (a missed word, a laugh)
   stays and is reported in "notes": listen to it.
3. NO CUT INSIDE A WORD: a clip never starts after its first word's onset or ends before its last word's end;
   a clip never reaches into a word that is not in it (the word before or after in the source).
4. Noise before the first word (for example the tap of a tablet): when the first word starts with a voiced sound and the voice's pitch
   begins more than 0.08 s after the measured onset, the onset was noise: the clip starts 0.03 s before the pitch.
5. A piece shorter than --min-piece s (0.30) keeps its pause and joins its neighbour (a 2-9 frame clip reads as a glitch).
6. FRAMES: every in and out point is a whole frame at the file's REAL rate, so the picture and the voice change on one frame
   (everything changes on the cut frame). A pause cut that removes fewer than 2 frames is not made.
7. Loudness: each span is lifted or lowered to the median speech level of the chosen takes (max +-6 dB). The loudness TARGET of the
   whole voice is engine/voice's job.

timeline.json: {"source", "fps": "30/1", "fps_float", "duration", "duration_f",
  "clips": [{"i", "src_in", "src_out", "src_in_f", "src_out_f", "t", "t_f", "dur_f", "label", "lines", "span", "gain_db", "w0", "w1"}],
  "words": [{"w", "start", "end", "start_f", "end_f", "clip", "line", "src_i", "src_start", "src_end"}],
  "cuts": [t of each cut], "pause_cuts": [{"src_from", "src_to", "removed", "after", "before"}], "params", "notes"}
Seconds AND frames everywhere. The field names (clips: src_in, src_out, t, label, gain_db; words: w, start, end, clip, line, src_i)
follow an older timeline format, so checks written for that format can read it.
Python: the Editing Engine Python. ffmpeg for the render (libx264, LGPL/GPL build: a tool on the machine, not shipped code).
"""
import argparse, os, subprocess, sys
from fractions import Fraction

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import JOINING, Levels, ends_sentence, f2t, load_audio, load_json, save_json, t2f, toks, write_wav  # noqa: E402

SR16 = 16000


def first_voiced(L, t0, t1, lvl):
    """the first time in [t0, t1] where the voice has a pitch and is at most 20 dB under the span level, for 30 ms"""
    run = 0
    t = t0
    while t < t1:
        ok = L.voiced(t) and L.level(t, t + 0.04) > lvl - 20
        run = run + 1 if ok else 0
        if run == 3:
            return t - 0.02
        t += 0.01
    return None


def voiced_islands(L, t0, t1, min_len=0.12):
    """runs of 0.12 s or more inside [t0, t1] that are louder than the soft line AND have a pitch: a voice that no word covers (a word whisper
    missed, a laugh, an "mm"). A click, a breath or a rustle has no pitch and is not an island."""
    out, cur = [], None
    t = t0
    while t < t1 - 0.01:
        ok = L.db[L.i(t)] >= L.soft and L.voiced(t, 0.03)
        if ok and cur is None:
            cur = t
        elif not ok and cur is not None:
            if t - cur >= min_len:
                out.append((cur, t))
            cur = None
        t += 0.01
    if cur is not None and t1 - cur >= min_len:
        out.append((cur, t1))
    return out


def gap_cuts(L, a, b, max_pause, keep_a, head):
    """The parts to remove between word a and word b (source seconds). Everything between a's true end and b's onset that is not voice is
    removed down to keep_a after a + head before b, when it is max_pause s or longer. A voiced island in the gap stays (with keep_a / head
    around it) and is reported. The word times are the refined ones (transcribe.py): a's end includes its soft ending, b's start its onset."""
    g0, g1 = a["end"], b["start"]
    if g1 - g0 < max_pause:
        return [], []
    isl = voiced_islands(L, g0 + 0.02, g1 - 0.02)
    edges = [g0] + [v for x in isl for v in x] + [g1]
    cuts = []
    for k in range(0, len(edges), 2):
        s0, s1 = edges[k], edges[k + 1]
        if s1 - s0 >= max_pause:
            cuts.append((s0 + (keep_a if k == 0 else 0.03), s1 - head))
    return cuts, isl


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[2])
    ap.add_argument("words"); ap.add_argument("takes"); ap.add_argument("out_dir")
    ap.add_argument("--lines", default=None, help="comma list of line ids, in order (default: every line)")
    ap.add_argument("--max-pause", type=float, default=0.15)
    ap.add_argument("--keep-mid", type=float, default=0.03)
    ap.add_argument("--keep-end", type=float, default=0.05)
    ap.add_argument("--head", type=float, default=0.03)
    ap.add_argument("--min-piece", type=float, default=0.30)
    ap.add_argument("--no-render", action="store_true")
    ap.add_argument("--crf", type=int, default=20)
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    D = load_json(a.words); TK = load_json(a.takes)
    W = D["words"]; fps = Fraction(D["fps"]); src = D["source"]
    wav16 = os.path.join(os.path.dirname(os.path.abspath(a.words)), "audio16k.wav")
    x16 = load_audio(wav16 if os.path.exists(wav16) else src, SR16)
    L = Levels(x16, SR16)
    notes = []
    if D.get("vfr"):
        notes.append("the source is VARIABLE frame rate: the frame times are approximate; convert it to a constant rate first")

    line_ids = a.lines.split(",") if a.lines else [l["id"] for l in TK["lines"]]
    text_of = {l["id"]: l["text"] for l in TK["lines"]}

    # 1. spans
    spans = []
    for lid in line_ids:
        t = TK["takes"].get(lid)
        if not t or not t.get("chosen"):
            notes.append(f"{lid}: no take to use (left out)"); continue
        c = next(x for x in t["candidates"] if x["id"] == t["chosen"])
        if spans and c["w0"] - spans[-1]["w1"] in (1, 2) and W[c["w0"]]["start"] - W[spans[-1]["w1"]]["end"] < 1.5:
            sp = spans[-1]; sp["w1"] = c["w1"]; sp["lines"].append((lid, c["w0"], c["w1"])); sp["takes"].append(c["id"]); sp["loud"].append(c["loud_db"])
        else:
            spans.append({"w0": c["w0"], "w1": c["w1"], "lines": [(lid, c["w0"], c["w1"])], "takes": [c["id"]], "loud": [c["loud_db"]]})
    line_of = {}
    for sp in spans:
        for lid, w0, w1 in sp["lines"]:
            for i in range(w0 - 1, w1 + 1):
                if i >= w0 or i not in line_of:
                    line_of[i] = lid

    # 2-5. pieces of each span, in source seconds
    pieces, pause_cuts = [], []
    for si, sp in enumerate(spans):
        ws = list(range(sp["w0"], sp["w1"] + 1))
        lvl = float(np.percentile(L.db[L.i(W[sp["w0"]]["start"]):L.i(W[sp["w1"]]["end"])], 70))
        on = W[sp["w0"]]["start"]
        fw = W[sp["w0"]]["w"].lower().lstrip("'\"")
        if fw and fw[0] in "aeiouywlrmnbdgvzj":
            fv = first_voiced(L, on, on + 0.8, lvl)
            if fv is not None and fv - on > 0.08:
                to = min(fv - 0.03, (W[sp["w0"]].get("start_fa") or on) - 0.03)
                if to > on + 0.02:
                    notes.append(f"span {si} ({' + '.join(l for l, _, _ in sp['lines'])}): noise before \"{W[sp['w0']]['w']}\": onset {on:.3f} -> {to:.3f}")
                    on = to
        off = W[sp["w1"]]["end"]
        nxt = spans[si + 1] if si + 1 < len(spans) else None
        joins = nxt is not None and toks(W[nxt["w0"]]["w"])[:1] and toks(W[nxt["w0"]]["w"])[0] in JOINING
        end_tail = a.keep_end if ends_sentence(W[sp["w1"]]["w"]) and not joins else a.keep_mid
        # the pauses inside the span
        cuts = []
        for i, j in zip(ws, ws[1:]):
            keep_a = a.keep_end if ends_sentence(W[i]["w"]) else a.keep_mid
            parts, isl = gap_cuts(L, W[i], W[j], a.max_pause, keep_a, a.head)
            for x0, x1 in isl:
                notes.append(f"voice with no word kept between '{W[i]['w']}' and '{W[j]['w']}' (src {x0:.2f}-{x1:.2f} s): listen")
            for c0, c1 in parts:
                f0, f1 = t2f(c0, fps, "ceil"), t2f(c1, fps, "floor")   # whole frames, inside the gap: the cut shrinks, never grows
                if f1 - f0 >= 2:
                    cuts.append((f0, f1, i, j))
        # the span's own in / out frames: round, but never closer than 0.01 s to the voice, never into a word outside the span
        fin = t2f(on - a.head, fps)
        if f2t(fin, fps) > on - 0.01:
            fin = t2f(on - 0.01, fps, "floor")
        if sp["w0"] > 0 and f2t(fin, fps) < W[sp["w0"] - 1]["end"]:
            fin = t2f(W[sp["w0"] - 1]["end"], fps, "ceil")
            notes.append(f"span {si}: head stops at the end of '{W[sp['w0'] - 1]['w']}' (the word before, not in the cut)")
        fout = t2f(off + end_tail, fps)
        if f2t(fout, fps) < off + 0.01:
            fout = t2f(off + 0.01, fps, "ceil")
        if sp["w1"] + 1 < len(W) and f2t(fout, fps) > W[sp["w1"] + 1]["start"]:
            fout = t2f(W[sp["w1"] + 1]["start"], fps, "floor")
            notes.append(f"span {si}: tail stops at the start of '{W[sp['w1'] + 1]['w']}' (the word after, not in the cut)")
        # pieces = [fin, fout) minus the cuts; a piece shorter than min_piece keeps its pause (the cut on its side is dropped)
        bounds = [fin] + [v for f0, f1, _, _ in cuts for v in (f0, f1)] + [fout]
        segs = [[bounds[k], bounds[k + 1]] for k in range(0, len(bounds), 2)]
        used = list(cuts)
        changed = True
        while changed and len(segs) > 1:
            changed = False
            for k, (p0, p1) in enumerate(segs):
                if f2t(p1 - p0, fps) < a.min_piece:
                    # join with the shorter neighbour (drop the cut between them)
                    if k == 0: m = 0
                    elif k == len(segs) - 1: m = k - 1
                    else: m = k - 1 if (segs[k - 1][1] - segs[k - 1][0]) < (segs[k + 1][1] - segs[k + 1][0]) else k
                    segs[m] = [segs[m][0], segs[m + 1][1]]; del segs[m + 1]; del used[m]
                    changed = True
                    break
        for f0, f1, i, j in used:
            pause_cuts.append({"src_from": round(f2t(f0, fps), 4), "src_to": round(f2t(f1, fps), 4), "removed": round(f2t(f1 - f0, fps), 4),
                               "after": W[i]["w"], "before": W[j]["w"]})
        for p0, p1 in segs:
            pieces.append({"span": si, "in_f": p0, "out_f": p1, "label": " + ".join(f"{l} take {k_}" for (l, _, _), k_ in zip(sp["lines"], sp["takes"])),
                           "lines": [l for l, _, _ in sp["lines"]], "loud": float(np.mean(sp["loud"])), "w0": sp["w0"], "w1": sp["w1"]})

    # 7. loudness match per span
    med = float(np.median([p["loud"] for p in pieces])) if pieces else 0.0
    clips, words, t_f = [], [], 0
    for p in pieces:
        s0, s1 = f2t(p["in_f"], fps), f2t(p["out_f"], fps)
        mine = [i for i in range(p["w0"], p["w1"] + 1) if s0 - 1e-6 <= (W[i]["start"] + W[i]["end"]) / 2 < s1]
        if not mine:
            notes.append(f"a piece with no word ({s0:.2f}-{s1:.2f} s) left out"); continue
        c = {"i": len(clips), "src_in": round(s0, 5), "src_out": round(s1, 5), "src_in_f": p["in_f"], "src_out_f": p["out_f"],
             "t": round(f2t(t_f, fps), 5), "t_f": t_f, "dur_f": p["out_f"] - p["in_f"], "label": p["label"],
             "lines": sorted({line_of.get(i, p["lines"][0]) for i in mine}, key=lambda l: line_ids.index(l) if l in line_ids else 0),
             "span": p["span"], "gain_db": round(max(-6.0, min(6.0, med - p["loud"])), 1), "w0": mine[0], "w1": mine[-1]}
        for i in mine:
            w = W[i]
            st, en = max(w["start"], s0), min(w["end"], s1)
            ts, te = c["t"] + st - s0, c["t"] + en - s0
            words.append({"w": w["w"], "start": round(ts, 4), "end": round(te, 4), "start_f": t2f(ts, fps, "floor"), "end_f": t2f(te, fps, "ceil"),
                          "clip": c["i"], "line": line_of.get(i), "src_i": i, "src_start": w["start"], "src_end": w["end"]})
        clips.append(c)
        t_f += c["dur_f"]
    dur = f2t(t_f, fps)
    TL = {"source": src, "fps": D["fps"], "fps_float": float(fps), "duration": round(dur, 5), "duration_f": t_f,
          "clips": clips, "words": words, "cuts": [c["t"] for c in clips[1:]], "pause_cuts": pause_cuts,
          "params": {"max_pause": a.max_pause, "keep_mid": a.keep_mid, "keep_end": a.keep_end, "head": a.head, "min_piece": a.min_piece,
                     "room_db": round(L.room, 1), "speech_line_db": round(L.thr, 1), "soft_db": round(L.soft, 1)},
          "lines_used": line_ids, "line_text": {k: text_of.get(k) for k in line_ids}, "made_by": "engine/cut/cut.py", "notes": notes}
    save_json(TL, os.path.join(a.out_dir, "timeline.json"))
    print(f"{len(spans)} spans -> {len(clips)} clips, {len(words)} words, {dur:.2f} s ({t_f} frames at {D['fps']}); {len(pause_cuts)} pauses cut")
    for c in clips:
        txt = " ".join(W[i]["w"] for i in range(c["w0"], c["w1"] + 1))
        print(f"  t {c['t']:6.2f}  src {c['src_in']:7.2f}-{c['src_out']:7.2f} ({c['dur_f']:3d} fr) gain {c['gain_db']:+.1f}  {txt[:70]}")
    for n in notes:
        print("  note: " + n)

    # the voice: the source audio at its own rate, every clip sample-exact on its frames, a 4 ms fade at each edge (no click)
    sr = D.get("audio_sr") or 48000
    X = load_audio(src, sr)
    N = int(round(dur * sr))
    V = np.zeros(N, dtype=np.float32)
    fade = int(0.004 * sr)
    for c in clips:
        a0, a1 = int(round(c["src_in_f"] / fps * sr)), int(round(c["src_out_f"] / fps * sr))
        t0 = int(round(c["t_f"] / fps * sr))
        seg = X[a0:a1].copy() * np.float32(10 ** (c["gain_db"] / 20))
        if len(seg) > 2 * fade:
            ramp = np.linspace(0, 1, fade, dtype=np.float32)
            seg[:fade] *= ramp; seg[-fade:] *= ramp[::-1]
        n = min(len(seg), N - t0)
        V[t0:t0 + n] += seg[:n]
    vp = os.path.join(a.out_dir, "voice.wav")
    write_wav(vp, V, sr)
    print(f"-> {vp} ({len(V) / sr:.3f} s, {sr} Hz)")
    if a.no_render:
        return
    # the rough cut: the source frames of each clip, in order (one decode pass: select by frame number), with voice.wav
    sel = "+".join(f"between(n,{c['src_in_f']},{c['src_out_f'] - 1})" for c in clips)
    fpath = os.path.join(a.out_dir, "select_filter.txt")
    # fps= first: a phone file that drops a frame (variable frame rate) gets a constant frame grid, so frame n = time n / fps, as in the
    # timeline (for a constant-rate file it changes nothing). An HDR phone file (HLG / PQ) is tone-mapped to SDR Rec.709 (x264 8-bit).
    trc = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_transfer", "-of", "csv=p=0", src],
                         capture_output=True, text=True).stdout.strip()
    hdr = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,"
           if trc in ("arib-std-b67", "smpte2084") else "")
    if hdr:
        print(f"  the source is HDR ({trc}): tone-mapped to SDR Rec.709 in the rough cut")
    with open(fpath, "w") as f:
        f.write(f"[0:v]fps={fps.numerator}/{fps.denominator},select='{sel}',setpts=N/({fps.numerator}/{fps.denominator})/TB,{hdr}format=yuv420p[v]")
    out = os.path.join(a.out_dir, "rough_cut.mp4")
    def enc(opt):
        return subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", src, "-i", vp, opt, fpath,
                               "-map", "[v]", "-map", "1:a", "-r", D["fps"], "-c:v", "libx264", "-crf", str(a.crf), "-preset", "fast",
                               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], capture_output=True, text=True)
    # the filter comes from a file: "-/filter_complex FILE" in ffmpeg 7+ (newer builds dropped -filter_complex_script); older builds: the old option
    r = enc("-/filter_complex")
    if r.returncode and ("Unrecognized option" in r.stderr or "not found" in r.stderr.lower()):
        r = enc("-filter_complex_script")
    if r.returncode:
        raise SystemExit("ffmpeg failed: " + r.stderr[-1500:])
    print(f"-> {out}")


if __name__ == "__main__":
    main()
