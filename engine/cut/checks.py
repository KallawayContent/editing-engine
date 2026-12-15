"""checks.py TIMELINE.json [--words WORDS.json] [--voice VOICE.wav] [--video ROUGH.mp4] [--max 0.15] [--strict] [--json OUT.json]
CHECKS OF A CUT, ON THE OUTPUT (a listen proxy: the numbers a careful listener would catch). Prints every failure; exit 1 with --strict.

1. FRAMES: every in / out point and every clip start is a whole frame at the file's real rate; the voice and the video are as long as
   the timeline (to the sample / to the frame).
2. WORD EDGES: no clip edge inside a word (a cut once clipped the soft end of "productive").
   a. The clip's own first / last word reaches past the edge AND the voice in the source goes on past the edge (3 x 10 ms over the
      line = the room tone + 12 dB, at least the speaker's median - 13 dB).
   b. A word that is NOT in the clip starts before its out point (or ends after its in point): the next word leaks in.
   c. Independent of the word times: the voice is loud on both sides of an edge (the 30 ms before and after it, 6 dB under the median
      or louder): the cut is inside running speech.
   d. A pause cut (a removed stretch under 1.5 s with no word in it) removes a sound louder than the soft line: the release of a final
      "k" / "t" or a soft ending was cut (found on a test recording: "seek" lost its "k").
3. WORD DRIFT: voice in the part of a clip after its last word (or before its
   first word) that no word covers: 6+ frames at 18 dB or less under the clip's loud level. A word is misplaced or missing there.
4. PAUSES HEARD: on the voice as it plays, every stretch of --max s (0.15) or more that is 20 dB
   or more under the speech level, with the words around it and whether a cut is in it. It FAILS when --max s or more of it is silent
   in the source (the speech mask); a stretch that is mostly the low voice (a stop consonant, a soft ending, a soft "f" or "w") is
   listed as a "soft dip": a cut there would clip a word. Also the silence at each cut.
5. CLIP EDGES: a breath, a click or a rustle in the head (before the first word) or the tail (after the last word): unvoiced sound,
   mostly over 3 kHz, 10 dB over the room tone, for 30 ms or more; and a clip that starts or ends on loud voice (an onset or an ending
   that may be clipped).
Works on an older timeline format too (clips with src_in / src_out / t; words with src_i): pass --words (engine words.json of the same
source) and the voice is rebuilt from the source.
Python: the Editing Engine Python. No model.
"""
import argparse, json, os, subprocess, sys
from fractions import Fraction

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Levels, load_audio, load_json, probe, save_json  # noqa: E402

SR = 16000


def build_voice(TL, X, sr, fps):
    dur = TL.get("duration_f")
    dur = dur / float(fps) if dur else TL["duration"]
    V = np.zeros(int(round(dur * sr)) + sr, dtype=np.float32)
    for c in TL["clips"]:
        a0, a1 = int(round(c["src_in"] * sr)), int(round(c["src_out"] * sr))
        t0 = int(round(c["t"] * sr))
        seg = X[a0:a1] * np.float32(10 ** (c.get("gain_db", 0) / 20))
        n = max(0, min(len(seg), len(V) - t0))
        V[t0:t0 + n] += seg[:n]
    return V[:int(round(dur * sr))]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("timeline"); ap.add_argument("--words", default=None); ap.add_argument("--voice", default=None)
    ap.add_argument("--video", default=None); ap.add_argument("--src", default=None)
    ap.add_argument("--max", type=float, default=0.15); ap.add_argument("--strict", action="store_true"); ap.add_argument("--json", default=None)
    a = ap.parse_args()
    TL = load_json(a.timeline)
    d = os.path.dirname(os.path.abspath(a.timeline))
    src = a.src or TL.get("source")
    words_p = a.words or (os.path.join(os.path.dirname(d), "words.json") if os.path.exists(os.path.join(os.path.dirname(d), "words.json")) else None)
    WD = load_json(words_p) if words_p else None
    if not src and WD:
        src = WD["source"]
    fps = Fraction(TL["fps"]) if isinstance(TL.get("fps"), str) else probe(src)["fps"]
    W = WD["words"] if WD else None
    voice_p = a.voice or (os.path.join(d, "voice.wav") if "made_by" in TL and os.path.exists(os.path.join(d, "voice.wav")) else None)
    video_p = a.video or (os.path.join(d, "rough_cut.mp4") if "made_by" in TL and os.path.exists(os.path.join(d, "rough_cut.mp4")) else None)
    fails, warns, info = [], [], []

    xs = load_audio(src, SR); LS = Levels(xs, SR)          # the source
    if voice_p:
        xv = load_audio(voice_p, SR)
    else:
        xv = build_voice(TL, xs, SR, fps)
    LV = Levels(xv, SR)                                    # the voice as it plays
    clips = TL["clips"]
    dur = TL.get("duration_f", None)
    dur_s = dur / float(fps) if dur is not None else TL["duration"]

    # 1. frames
    fr = lambda t: abs(t * float(fps) - round(t * float(fps))) < 0.05  # noqa: E731  (0.05 frame: a time written with 3 decimals)
    bad = [k for k, c in enumerate(clips) if not (fr(c["src_in"]) and fr(c["src_out"]) and fr(c["t"]))]
    if bad: fails.append(f"FRAMES: clips {bad} have an in / out / start that is not on a whole frame")
    for k in range(1, len(clips)):
        if abs(clips[k]["t"] - (clips[k - 1]["t"] + clips[k - 1]["src_out"] - clips[k - 1]["src_in"])) > 0.5 / float(fps):
            fails.append(f"FRAMES: clip {k} does not start where clip {k - 1} ends (a gap or an overlap on the timeline)")
    if voice_p:
        vd = len(xv) / SR
        if abs(vd - dur_s) > 1.5 / SR * 3 + 1e-3:
            fails.append(f"FRAMES: the voice is {vd:.4f} s, the timeline {dur_s:.4f} s")
    if video_p:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=nb_frames,r_frame_rate:format=duration",
                              "-of", "json", video_p], capture_output=True, text=True).stdout
        J = json.loads(out); nb = J["streams"][0].get("nb_frames")
        if nb and dur is not None and abs(int(nb) - dur) > 0:
            fails.append(f"FRAMES: the rough cut has {nb} frames, the timeline {dur}")
        info.append(f"rough cut: {nb} frames at {J['streams'][0]['r_frame_rate']}, {float(J['format']['duration']):.3f} s")

    # 2. word edges
    line = max(LS.room + 12, LS.median - 13)
    loud = LS.median - 6

    def over(t0, t1, thr):
        return [i * LS.STEP for i in range(LS.i(t0), LS.i(t1)) if LS.db[i] >= thr]

    for k, c in enumerate(clips):
        s0, s1 = c["src_in"], c["src_out"]
        cont_end = k + 1 < len(clips) and abs(clips[k + 1]["src_in"] - s1) < 0.02
        cont_beg = k > 0 and abs(clips[k - 1]["src_out"] - s0) < 0.02
        lab = f"clip {k} ({c.get('label', '')[:40]})"
        if W is not None:
            # the clip's own words = the source words whose middle is inside the clip (by time, so a foreign timeline works too)
            idx = [i for i, w in enumerate(W) if s0 <= (w["start"] + w["end"]) / 2 < s1]
            if idx and not cont_end:
                wl = W[idx[-1]]
                if wl["end"] > s1 + 0.02 and len(over(s1, min(s1 + 0.25, wl["end"] + 0.05), line)) >= 3:
                    fails.append(f"CUT INSIDE A WORD: {lab} ends inside '{wl['w']}' (out {s1:.3f}, the word ends {wl['end']:.3f})")
                if idx[-1] + 1 < len(W) and W[idx[-1] + 1]["start"] < s1 - 0.01:
                    nw = W[idx[-1] + 1]
                    fails.append(f"WORD LEAKS IN: {lab} ends at {s1:.3f} after '{nw['w']}' (not in the clip) starts at {nw['start']:.3f}")
            if idx and not cont_beg:
                wf = W[idx[0]]
                if wf["start"] < s0 - 0.02 and len(over(max(s0 - 0.25, wf["start"] - 0.05), s0, line)) >= 3:
                    fails.append(f"CUT INSIDE A WORD: {lab} starts inside '{wf['w']}' (in {s0:.3f}, the word starts {wf['start']:.3f})")
                if idx[0] > 0 and W[idx[0] - 1]["end"] > s0 + 0.01:
                    pw = W[idx[0] - 1]
                    fails.append(f"WORD LEAKS IN: {lab} starts at {s0:.3f} before '{pw['w']}' (not in the clip) ends at {pw['end']:.3f}")
        if not cont_end and len(over(s1 - 0.03, s1, loud)) >= 2 and len(over(s1, s1 + 0.03, loud)) >= 2:
            fails.append(f"CUT IN RUNNING SPEECH: {lab} out {s1:.3f}: the voice is loud on both sides of the edge")
        if not cont_beg and len(over(s0 - 0.03, s0, loud)) >= 2 and len(over(s0, s0 + 0.03, loud)) >= 2:
            fails.append(f"CUT IN RUNNING SPEECH: {lab} in {s0:.3f}: the voice is loud on both sides of the edge")

    # 2d. REMOVED SOUND: a short removed stretch between two clips (under 1.5 s, no word in it: a pause cut) must hold only silence or a
    # breath. A frame there louder than the soft line (the speaker's median - 13 dB) is probably part of a word: the release of a final "k" / "t",
    # a soft ending, or a word whisper missed.
    for k in range(1, len(clips)):
        r0, r1 = clips[k - 1]["src_out"], clips[k]["src_in"]
        if not (0.02 < r1 - r0 < 1.5):
            continue
        if W is not None and any(r0 < (w["start"] + w["end"]) / 2 < r1 for w in W):
            continue
        loud_fr = [i * LS.STEP for i in range(LS.i(r0), LS.i(r1)) if LS.db[i] >= LS.soft]
        if len(loud_fr) >= 1:
            fails.append(f"REMOVED SOUND: the cut before clip {k} removes src {r0:.2f}-{r1:.2f} s, and {len(loud_fr) * 10} ms of it is louder than "
                         f"the soft line ({LS.soft:.0f} dB) at {loud_fr[0]:.2f} s: part of a word?")

    # 3. word drift (tails and heads with voice and no word)
    for k, c in enumerate(clips):
        ws = [w for w in TL["words"] if w.get("clip") == k]
        if not ws:
            continue
        end_t = c["t"] + c["src_out"] - c["src_in"]
        hop = 1 / float(fps)
        for kind, t0, t1 in (("after the last word", max(w["end"] for w in ws), end_t), ("before the first word", c["t"], min(w["start"] for w in ws))):
            if t1 - t0 < 0.20 or (kind.startswith("after") and k + 1 == len(clips) and False):
                continue
            s_a = c["src_in"] + (t0 - c["t"]) + (0.05 if kind.startswith("after") else 0)
            s_b = c["src_in"] + (t1 - c["t"]) - (0 if kind.startswith("after") else 0.05)
            lv = [LS.level(c["src_in"] + q * hop, c["src_in"] + (q + 1) * hop) for q in range(int((c["src_out"] - c["src_in"]) / hop))]
            ref = float(np.percentile(lv, 90)) if lv else -20
            n_v = sum(1 for q in np.arange(s_a, s_b - hop / 2, hop) if LS.level(q, q + hop) > ref - 18)
            if n_v >= 6:
                warns.append(f"WORD DRIFT: clip {k} has {n_v} voiced frames in the {t1 - t0:.2f} s {kind} with no word: a word is misplaced or missing")

    # 4. pauses heard (on the voice)
    sp = LV.speech_level
    dead = LV.db < sp - 20
    cuts = [c["t"] for c in clips[1:]]
    words = TL["words"]
    pauses = []
    k = 0
    while k < len(dead):
        if not dead[k]:
            k += 1; continue
        j = k
        while j < len(dead) and dead[j]:
            j += 1
        t0, t1 = k * LV.STEP, j * LV.STEP
        if t1 - t0 >= a.max and t0 > 0.05 and t1 < dur_s - 0.05:
            before = [w for w in words if w["start"] < t0][-1:] or [{"w": "(start)"}]
            after = [w for w in words if w["start"] >= t0 - 0.02][:1] or [{"w": "(end)"}]
            cut = [cc for cc in cuts if t0 - 0.02 <= cc <= t1 + 0.02]
            pauses.append({"from": round(t0, 2), "to": round(t1, 2), "len": round(t1 - t0, 2), "after": before[0]["w"], "before": after[0]["w"],
                           "cut": round(cut[0], 3) if cut else None})
        k = j
    def src_of(t):   # a voice time -> its source time
        for c in clips:
            if c["t"] - 1e-6 <= t < c["t"] + c["src_out"] - c["src_in"]:
                return c["src_in"] + t - c["t"]
        return None

    for p in pauses:
        # how much of it is SILENCE in the source (the speech mask: under the room tone + 12 dB, no "s" hiss): the part a cut could remove.
        # The rest is the voice at a low level (a soft ending, a stop consonant, a soft first sound): a dip, not a pause to cut.
        sil = sum(1 for q in np.arange(p["from"], p["to"], 0.01) if (lambda st: st is not None and not LS.speech[LS.i(st)])(src_of(q))) * 0.01
        p["silent"] = round(sil, 2)
        txt = (f"{p['from']:.2f}-{p['to']:.2f} s ({p['len']:.2f} s, {sil:.2f} s of it silent) after '{p['after']}' before '{p['before']}'"
               + (f" (at the cut {p['cut']:.2f})" if p["cut"] is not None else " (inside a clip)"))
        if sil >= a.max:
            fails.append("PAUSE HEARD: " + txt)
        else:
            info.append("soft dip (the voice low, not silent; not cut): " + txt)
    # the gap at each cut: dead air on both sides of the cut
    gaps = []
    for cc in cuts:
        i = LV.i(cc)
        a_ = i
        while a_ > 0 and dead[a_ - 1] and (i - a_) < 100:
            a_ -= 1
        b_ = i
        while b_ < len(dead) and dead[b_] and (b_ - i) < 100:
            b_ += 1
        gaps.append((b_ - a_) * LV.STEP)
    if gaps:
        info.append(f"silence at the cuts: median {np.median(gaps):.2f} s, max {max(gaps):.2f} s (target about 0.06-0.08 s)")
    allgaps = []
    k = 0
    while k < len(dead):
        if dead[k]:
            j = k
            while j < len(dead) and dead[j]:
                j += 1
            if 0 < k and j < len(dead):
                allgaps.append((j - k) * LV.STEP)
            k = j
        else:
            k += 1
    if allgaps:
        info.append(f"every silence the viewer hears: {len(allgaps)}, median {np.median(allgaps):.2f} s, max {max(allgaps):.2f} s, "
                    f"{sum(1 for g in allgaps if g >= a.max)} of {a.max:.2f} s or more")

    # 5. clip edges: breath / noise in the head or tail, loud voice at the very edge
    for k, c in enumerate(clips):
        ws = [w for w in TL["words"] if w.get("clip") == k]
        if not ws:
            continue
        s_first = c["src_in"] + min(w["start"] for w in ws) - c["t"]
        s_last = c["src_in"] + max(w["end"] for w in ws) - c["t"]
        for kind, t0, t1 in (("head", c["src_in"], s_first - 0.01), ("tail", s_last + 0.01, c["src_out"])):
            noisy = 0; t = t0
            while t < t1 - 0.01:
                if LS.db[LS.i(t)] > LS.room + 10 and LS.hf_ratio(t, t + 0.01) > 0.5 and not LS.voiced(t, 0.03):
                    noisy += 1
                t += 0.01
            if noisy >= 3:
                warns.append(f"EDGE NOISE: clip {k} {kind} ({t1 - t0:.2f} s) has {noisy * 10} ms of breath / click / rustle (unvoiced, high band)")
        cont_beg = k > 0 and abs(clips[k - 1]["src_out"] - c["src_in"]) < 0.02
        cont_end = k + 1 < len(clips) and abs(clips[k + 1]["src_in"] - c["src_out"]) < 0.02
        if not cont_beg and LS.level(c["src_in"], c["src_in"] + 0.01) >= LS.speech_level - 15:
            warns.append(f"EDGE: clip {k} starts on loud voice ({LS.level(c['src_in'], c['src_in'] + 0.01):.0f} dB): an onset may be clipped")
        if not cont_end and LS.level(c["src_out"] - 0.01, c["src_out"]) >= LS.speech_level - 15:
            warns.append(f"EDGE: clip {k} ends on loud voice ({LS.level(c['src_out'] - 0.01, c['src_out']):.0f} dB): an ending may be clipped")

    print(f"checks of {a.timeline}: {len(clips)} clips, {dur_s:.2f} s; source room tone {LS.room:.1f} dB, word line {line:.1f} dB")
    for x in info: print("  " + x)
    for x in fails: print("  FAIL  " + x)
    for x in warns: print("  WARN  " + x)
    print(f"  {len(fails)} failure(s), {len(warns)} warning(s)")
    if a.json:
        save_json({"fails": fails, "warns": warns, "info": info, "pauses": pauses, "cut_gaps": [round(g, 3) for g in gaps]}, a.json)
    if a.strict and fails:
        sys.exit(1)


if __name__ == "__main__":
    main()
