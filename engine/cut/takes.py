"""takes.py WORDS.json OUT_TAKES.json [--script SCRIPT] [--src VIDEO] [--keep-chosen]
FIND EVERY TAKE OF EVERY LINE IN A RAW RECORDING, SCORE THEM, PICK THE BEST, KEEP THE OTHERS AS ALTERNATES.

Two modes:
- WITH A SCRIPT (--script lines.json | lines.txt): each script line is searched in the word stream (fuzzy windows; contractions and
  punctuation ignored). The rule: the fastest + loudest good take.
  lines.json = {"lines": [{"id": "L1", "text": "..."}]} or a JSON list of strings; .txt = one line a line.
- WITH NO SCRIPT (users often have none): the lines are found from the recording itself.
  1. Utterances: the words split at a sentence end, at a pause of 0.6 s or more, and after a cut-off word ("start-", "start...").
  2. A restart at the end of an utterance: when its last 2-8 words are the first words of the next utterance ("...seek information, and
     seeking this" | "and seeking this information feels like..."), those words become their own utterance (a false start).
  3. Takes of one line: two utterances (at most 6 apart, 90 s) are the same line when their wording is 72 % the same, or when the earlier
     one is the start of the later one (a false start). Each group = one line; the lines keep the order of the recording.
  4. The line's text = the take most like the other takes (the most complete one on a tie).
  5. Asides ("okay", "wait, let me redo that"; and at the very start or end of the recording, short courtesy words such as "Okay." or
     "Thank you." said to the person filming) are listed and left out of the lines.

Gates (a take fails on any): incomplete (< 0.80 like the line), restart (a repeated word or word pair the line does
not have), filler (um, uh), hesitation (a pause over 0.50 s inside it), inside other speech (no pause or sentence edge at its start and
end), low confidence (whisper < 0.50), STUMBLE (voice with no word inside the take, 0.25 s or more: whisper left a
stumble out), blurry (< 0.6 x the line's median sharpness), and for the FIRST line only: opens mid-motion (the video's first frame).
Wording first: only the takes closest to the line's wording stay in the race.
Score (higher = better): z(words per second) + z(speech loudness) (the rule: fast + loud = energy)
  - 0.3 for each pause of 0.30-0.50 s inside it (fluency)  - 0.4 when its start or end is not clean (a breath or a click at the edge)
  + 0.25 x z(whisper confidence). (The aligner score is reported as "fa" but not used: the MMS aligner gave 0.00-0.13 on words
  it placed within 20 ms on a test recording.)
Continuity: when the best takes of two neighbour lines are one recording (the next word, or one joining word, under 1.5 s), the pair
gets +0.6, so the cut does not cut inside running speech.
Takes are labelled A, B, C ... in recording order. --keep-chosen keeps a "chosen" already in OUT_TAKES.json (a manual swap).

Output: {"mode", "source", "lines": [{"id", "text"}], "takes": {"L1": {"auto", "chosen", "candidates": [...]}}, "asides", "utterances"}
Each candidate: id, w0, w1 (word indexes of words.json), src_start, src_end, start_f, end_f, text, match, wps, loud_db, conf, fa,
missing / changed / extra / diff (weighted wording differences), pauses, stumble_s, edge_clean, sharp, fails, score.
Python: the Editing Engine Python (numpy, opencv-python-headless). No ML model in this tool.
"""
import argparse, difflib, json, os, sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import FILLER, JOINING, STOP, Levels, ends_sentence, load_audio, load_json, save_json, t2f, toks  # noqa: E402
from fractions import Fraction  # noqa: E402

META = {"okay", "ok", "wait", "sorry", "again", "redo", "restart", "hold", "hang", "start", "over", "one", "more", "time", "let", "me",
        "try", "that", "cut", "take", "uh", "um", "oops", "hmm", "no", "yeah", "alright", "right", "so", "lets", "us"}
EDGE_META = {"thank", "thanks", "you", "bye", "done", "good", "cool", "perfect", "great", "is", "that", "it", "how", "was", "ready", "go",
             "and", "action", "rolling", "recording"}
SR = 16000


def wtok(w):
    return toks(w["w"])


def dup_pairs(t):
    n = sum(1 for k in range(len(t) - 1) if t[k] == t[k + 1])
    n += sum(1 for k in range(len(t) - 3) if t[k:k + 2] == t[k + 2:k + 4])
    return n


class Ctx:
    def __init__(self, words_p, src):
        self.D = load_json(words_p)
        self.W = self.D["words"]
        self.fps = Fraction(self.D["fps"])
        self.src = src or self.D["source"]
        wav = os.path.join(os.path.dirname(os.path.abspath(words_p)), "audio16k.wav")
        self.x = load_audio(wav if os.path.exists(wav) else self.src, SR)
        self.L = Levels(self.x, SR)
        self.unc = self.D.get("uncovered", [])
        # token stream with a map back to word indexes
        self.T, self.TW = [], []
        for i, w in enumerate(self.W):
            for t in wtok(w):
                self.T.append(t); self.TW.append(i)

    def gap_before(self, i):
        return self.W[i]["start"] - self.W[i - 1]["end"] if i > 0 else 9.0

    def gap_after(self, i):
        return self.W[i + 1]["start"] - self.W[i]["end"] if i + 1 < len(self.W) else 9.0

    def loud_db(self, t0, t1):
        a, b = self.L.i(t0), self.L.i(t1)
        return float(np.percentile(self.L.db[a:b], 70)) if b - a >= 3 else -90.0

    def edge_clean(self, w0, w1):
        """(head, tail): no breath, click or stray voice in the 0.15 s just outside the take (other words count only when they are not
        the take's own neighbours in running speech)."""
        L = self.L
        s, e = self.W[w0]["start"], self.W[w1]["end"]
        lo = max(s - 0.15, self.W[w0 - 1]["end"] + 0.02 if w0 else 0.0)
        hi = min(e + 0.15, self.W[w1 + 1]["start"] - 0.02 if w1 + 1 < len(self.W) else 9e9)
        head = sum(L.speech[L.i(lo):L.i(s - 0.02)]) < 3 if s - 0.02 > lo else True
        tail = sum(L.speech[L.i(e + 0.02):L.i(hi)]) < 3 if hi > e + 0.02 else True
        return bool(head), bool(tail)

    def stumble(self, t0, t1):
        """seconds of real voice (the speech mask, not a breath) inside the take that no word covers"""
        n = 0
        for u in self.unc:
            a, b = max(u["start"], t0), min(u["end"], t1)
            if b > a:
                n += int(self.L.speech[self.L.i(a):self.L.i(b)].sum())
        return round(n * self.L.STEP, 3)


def sharpness(src, times):
    try:
        import cv2
    except ImportError:
        return None
    cap = cv2.VideoCapture(src)
    vals = []
    for t in times:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, fr = cap.read()
        if not ok:
            continue
        g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
        H, W = g.shape
        vals.append(cv2.Laplacian(g[int(0.05 * H):int(0.55 * H), int(0.15 * W):int(0.85 * W)], cv2.CV_64F).var())
    return float(np.median(vals)) if vals else None


def motion_first(src, t):
    """mean frame-to-frame change over the first 0.2 s from t (a small grey copy): a take that opens mid-motion smears the hook's first frame."""
    import cv2
    cap = cv2.VideoCapture(src)
    cap.set(cv2.CAP_PROP_POS_MSEC, max(0, t - 0.10) * 1000)
    prev, diffs = None, []
    for _ in range(7):
        ok, fr = cap.read()
        if not ok:
            break
        g = cv2.resize(cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY), (135, 240)).astype(np.float32)
        if prev is not None:
            diffs.append(float(np.abs(g - prev).mean()))
        prev = g
    return round(float(np.mean(diffs)), 2) if diffs else None


def measure(C, w0, w1, L_toks, prevL, nextL, run_on_ok=True):
    """All the numbers and gates of one take (word range w0..w1) against its line's tokens."""
    W = C.W
    ws = W[w0:w1 + 1]
    tt = [t for w in ws for t in wtok(w)]
    t0, t1 = ws[0]["start"], ws[-1]["end"]
    r = difflib.SequenceMatcher(None, tt, L_toks, autojunk=False).ratio()
    gaps = [ws[q + 1]["start"] - ws[q]["end"] for q in range(len(ws) - 1)]
    fails = []
    if r < 0.80: fails.append(f"incomplete {r:.2f}")
    if dup_pairs(tt) > dup_pairs(L_toks): fails.append("restart")
    if any(t in FILLER for t in tt) and not any(t in FILLER for t in L_toks): fails.append("filler")
    if gaps and max(gaps) > 0.50: fails.append(f"hesitation {max(gaps):.2f}s")
    if ws[-1]["w"].endswith(("-", "—")) or "-" in "".join(w["w"][-1:] for w in ws[:-1]): fails.append("cut-off word")
    # bounded: a pause, a sentence edge or a joining word at both ends; or the words outside are the neighbour line's (run-on)
    gb, ga = C.gap_before(w0), C.gap_after(w1)
    prev_w = W[w0 - 1] if w0 else None
    next_w = W[w1 + 1] if w1 + 1 < len(W) else None
    before = [t for w in W[max(0, w0 - 3):w0] for t in wtok(w)][-2:]
    after = [t for w in W[w1 + 1:w1 + 4] for t in wtok(w)][:2]
    comma_b = run_on_ok and prev_w is not None and len(before) == 2 and before == prevL[-2:]
    comma_a = run_on_ok and len(after) == 2 and after == nextL[:2]
    edge_b = gb >= 0.25 or comma_b or (prev_w is not None and (ends_sentence(prev_w["w"]) or (wtok(prev_w)[-1:] and wtok(prev_w)[-1] in JOINING)))
    edge_a = ga >= 0.25 or comma_a or ends_sentence(ws[-1]["w"]) or (next_w is not None and wtok(next_w)[:1] and wtok(next_w)[0] in JOINING)
    if not (edge_b and edge_a): fails.append("inside other speech")
    wt = lambda xs: sum(0.25 if x in STOP else 1.0 for x in xs)  # noqa: E731
    miss = rep = extra = 0.0
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, tt, L_toks, autojunk=False).get_opcodes():
        if op == "insert": miss += wt(L_toks[j1:j2])
        elif op == "delete": extra += wt(tt[i1:i2])
        elif op == "replace": rep += max(wt(tt[i1:i2]), wt(L_toks[j1:j2]))
    ps = [w["p"] for w in ws if w.get("p") is not None]
    conf = float(np.mean(ps)) if ps else 1.0
    fa = float(np.mean([w.get("fa_score") or 0.0 for w in ws]))
    if conf < 0.50: fails.append(f"low confidence {conf:.2f}")
    st = C.stumble(t0, t1)
    if st >= 0.25: fails.append(f"stumble: {st:.2f} s of voice with no word")
    eh, et = C.edge_clean(w0, w1)
    return {"w0": w0, "w1": w1, "src_start": round(t0, 3), "src_end": round(t1, 3),
            "start_f": t2f(t0, C.fps, "floor"), "end_f": t2f(t1, C.fps, "ceil"),
            "text": " ".join(w["w"] for w in ws), "match": round(r, 3),
            "wps": round(len(tt) / max(t1 - t0, 0.05), 2), "loud_db": round(C.loud_db(t0, t1), 1),
            "conf": round(conf, 3), "fa": round(fa, 3), "missing": miss, "changed": rep, "extra": extra, "diff": miss + rep + 0.5 * extra,
            "pauses": sum(1 for g in gaps if 0.30 <= g <= 0.50), "stumble_s": st, "edge_clean": [eh, et], "fails": fails}


# ---------------------------------------------------------------------------- with a script


def script_candidates(C, lines):
    """pick_takes.py's search: windows that start on one of the line's first 3 tokens, n-3 .. n+3 tokens long, >= 0.72 like the line;
    the best windows that do not overlap; each extended to its sentence end when the speech runs on (up to 5 words)."""
    T, TW, W = C.T, C.TW, C.W
    out = {}
    for li, line in enumerate(lines):
        L = toks(line["text"]); n = len(L)
        starts = {L[0], L[1] if n > 1 else L[0], L[2] if n > 2 else L[0]}
        cands = []
        for s in range(len(T)):
            if T[s] not in starts:
                continue
            for m in range(max(1, n - 3), n + 4):
                win = T[s:s + m]
                if len(win) < m:
                    break
                r = difflib.SequenceMatcher(None, win, L, autojunk=False).ratio()
                if r >= 0.72:
                    cands.append((r, s, s + m - 1))
        cands.sort(key=lambda c: (-c[0], c[2] - c[1]))
        taken, keep = set(), []
        for r, a, b in cands:
            span = set(range(a, b + 1))
            if span & taken:
                continue
            taken |= span; keep.append((r, a, b))
        keep.sort(key=lambda c: c[1])
        ranges = []
        for r, a, b in keep:
            ext = 0
            while ext < 5 and b + 1 < len(T):
                if TW[b + 1] == TW[b]:
                    b += 1; continue
                w_end, w_next = W[TW[b]], W[TW[b + 1]]
                if ends_sentence(w_end["w"]) or w_next["start"] - w_end["end"] >= 0.25 or T[b + 1] in JOINING:
                    break
                b += 1; ext += 1
                while b + 1 < len(T) and TW[b + 1] == TW[b]:
                    b += 1
            # a take starts on a whole word
            ranges.append((TW[a], TW[b]))
        out[line["id"]] = ranges
    return out


# ---------------------------------------------------------------------------- with no script


def utterances(C):
    W = C.W
    U, cur = [], []
    for i, w in enumerate(W):
        cur.append(i)
        cutoff = w["w"].endswith(("-", "—", "...", "…"))
        if i + 1 == len(W) or ends_sentence(w["w"]) or cutoff or C.gap_after(i) >= 0.6:
            U.append(cur); cur = []
    # a restart at the end of an utterance: its last k words = the next utterance's first k words
    out = []
    for k, u in enumerate(U):
        if k + 1 < len(U):
            nxt = [" ".join(wtok(W[i])) for i in U[k + 1]]
            mine = [" ".join(wtok(W[i])) for i in u]
            best = 0
            for m in range(2, min(8, len(u) - 1) + 1):
                if mine[-m:] == nxt[:m]:
                    best = m
            if best:
                out.append(u[:-best]); out.append(u[-best:]); continue
        out.append(u)
    return [u for u in out if u]


def group_lines(C, U):
    W = C.W
    tk = [[t for i in u for t in wtok(W[i])] for u in U]
    complete = [ends_sentence(W[u[-1]]["w"]) for u in U]
    aside = [len(t) <= 4 and all(x in META or x in FILLER for x in t) for t in tk]
    # at the very start or end of the recording, short courtesy words are talk to the person filming ("Okay." before the first line,
    # "Thank you." after the last one, in one raw test recording), not a line: the first / last utterances of 4 words or less in all
    for order in (range(len(U)), range(len(U) - 1, -1, -1)):
        run = []
        for i in order:
            run.append(i)
            words_ = [x for j in run for x in tk[j]]
            if len(words_) > 4:
                break
            if all(x in META or x in FILLER or x in EDGE_META for x in words_):
                for j in run:
                    aside[j] = True
    parent = list(range(len(U)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a

    false_start = set()
    for i in range(len(U)):
        if aside[i]:
            continue
        for j in range(i + 1, min(len(U), i + 7)):
            if aside[j] or W[U[j][0]]["start"] - W[U[i][-1]]["end"] > 90:
                continue
            a, b = tk[i], tk[j]
            if not a or not b:
                continue
            sim = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()
            fs = (len(a) < len(b) and len(a) >= 2 and difflib.SequenceMatcher(None, a, b[:len(a)], autojunk=False).ratio() >= 0.75
                  and (not complete[i] or len(a) <= 0.6 * len(b)))
            if sim >= 0.72 or fs:
                parent[find(i)] = find(j)
                if fs and sim < 0.72:
                    false_start.add(i)
    groups = {}
    for i in range(len(U)):
        if aside[i]:
            continue
        groups.setdefault(find(i), []).append(i)
    lines = []
    for g in sorted(groups.values(), key=lambda g: U[g[0]][0]):
        full = [i for i in g if i not in false_start] or g
        def central(i):
            return sum(difflib.SequenceMatcher(None, tk[i], tk[j], autojunk=False).ratio() for j in full if j != i)
        ref = max(full, key=lambda i: (round(central(i), 2), complete[i], len(tk[i]), U[i][0]))
        lines.append({"members": g, "ref": ref, "false_starts": sorted(set(g) & false_start)})
    asides = [i for i in range(len(U)) if aside[i]]
    return lines, asides


# ---------------------------------------------------------------------------- main


def pick(C, lines, ranges, first_line_id, keep_old):
    W = C.W
    ids = [l["id"] for l in lines]
    res = {}
    for li, line in enumerate(lines):
        L = toks(line["text"])
        prevL = toks(lines[li - 1]["text"]) if li else []
        nextL = toks(lines[li + 1]["text"]) if li + 1 < len(lines) else []
        takes = []
        for k, (w0, w1) in enumerate(ranges[line["id"]]):
            m = measure(C, w0, w1, L, prevL, nextL)
            m["id"] = chr(65 + k) if k < 26 else f"Z{k}"
            takes.append(m)
        for tk in takes:
            span = tk["src_end"] - tk["src_start"]
            tk["sharp"] = sharpness(C.src, [tk["src_start"] + span * f for f in (0.25, 0.5, 0.75)])
        sh = [t["sharp"] for t in takes if t["sharp"]]
        if sh:
            med = float(np.median(sh))
            for tk in takes:
                if tk["sharp"] is not None and tk["sharp"] < 0.6 * med:
                    tk["fails"].append(f"blurry {tk['sharp']:.1f} vs median {med:.1f}")
        if line["id"] == first_line_id and len(takes) > 1:
            for tk in takes:
                tk["motion_first"] = motion_first(C.src, tk["src_start"])
            ms = [t["motion_first"] for t in takes if t.get("motion_first") is not None]
            if ms:
                m0 = float(np.median(ms))
                for tk in takes:
                    if tk.get("motion_first") is not None and tk["motion_first"] > 1.5 * m0:
                        tk["fails"].append(f"opens mid-motion {tk['motion_first']:.1f} vs median {m0:.1f} (the video's first frame)")
        good = [t for t in takes if not t["fails"]]
        if good:
            least = min(t["diff"] for t in good)
            for t in good:
                if t["diff"] > least + 0.5:
                    t["fails"].append(f"wording: {t['diff']:g} differences vs best {least:g}")
            good = [t for t in good if t["diff"] <= least + 0.5]
        if good:
            z = lambda v: (np.array(v) - np.mean(v)) / (np.std(v) + 1e-9)  # noqa: E731
            zs, zl, zc = z([t["wps"] for t in good]), z([t["loud_db"] for t in good]), z([t["conf"] for t in good])
            for t, a_, b_, c_ in zip(good, zs, zl, zc):
                t["score"] = round(float(a_ + b_ - 0.3 * t["pauses"] - 0.4 * (not all(t["edge_clean"])) + 0.25 * c_), 2)
            best = max(good, key=lambda t: (t["score"], t["w0"]))["id"]
        else:
            best = max(takes, key=lambda t: (t["match"], -len(t["fails"]), t["w0"]))["id"] if takes else None
        chosen = keep_old.get(line["id"], {}).get("chosen")
        res[line["id"]] = {"auto": best, "chosen": chosen or best, "candidates": takes}
        print(f"{line['id']}: {len(takes)} takes, {len(good)} pass; pick {best}  |  " +
              "  ".join(f"{t['id']}{'*' if t['id'] == best else ''} {t['wps']}w/s {t['loud_db']}dB"
                        + ("" if not t["fails"] else " x[" + ",".join(f.split()[0] for f in t["fails"]) + "]") for t in takes))
    # continuity: the best pair of neighbour takes that are one recording gets +0.6
    for k in range(len(ids) - 1):
        A_, B_ = res[ids[k]], res[ids[k + 1]]
        pa = [c for c in A_["candidates"] if not c["fails"]]; pb = [c for c in B_["candidates"] if not c["fails"]]
        best_pair, best_val = None, None
        for ca in pa:
            for cb in pb:
                joined = cb["w0"] - ca["w1"] in (1, 2) and W[cb["w0"]]["start"] - W[ca["w1"]]["end"] < 1.5
                val = ca.get("score", 0) + cb.get("score", 0) + (0.6 if joined else 0)
                if best_val is None or val > best_val:
                    best_val, best_pair = val, (ca, cb, joined)
        if best_pair and best_pair[2]:
            ca, cb, _ = best_pair
            if not keep_old.get(ids[k], {}).get("chosen"):
                A_["chosen"] = A_["auto"] = ca["id"]
            if not keep_old.get(ids[k + 1], {}).get("chosen"):
                B_["chosen"] = B_["auto"] = cb["id"]
            print(f"continuity: {ids[k]} {ca['id']} + {ids[k + 1]} {cb['id']} run on in one recording")
    return res


def read_script(p):
    if p.endswith(".txt"):
        rows = [r.strip() for r in open(p) if r.strip()]
        return [{"id": f"L{k + 1}", "text": r} for k, r in enumerate(rows)]
    J = load_json(p)
    rows = J["lines"] if isinstance(J, dict) else J
    return [r if isinstance(r, dict) else {"id": f"L{k + 1}", "text": r} for k, r in enumerate(rows)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("words"); ap.add_argument("out")
    ap.add_argument("--script", default=None); ap.add_argument("--src", default=None)
    ap.add_argument("--keep-chosen", action="store_true")
    a = ap.parse_args()
    C = Ctx(a.words, a.src)
    old = load_json(a.out).get("takes", {}) if (a.keep_chosen and os.path.exists(a.out)) else {}
    if a.script:
        lines = read_script(a.script)
        ranges = script_candidates(C, lines)
        extra = {"mode": "script", "script": os.path.abspath(a.script)}
    else:
        U = utterances(C)
        G, asides = group_lines(C, U)
        lines, ranges = [], {}
        for k, g in enumerate(G):
            lid = f"L{k + 1}"
            ref = U[g["ref"]]
            lines.append({"id": lid, "text": " ".join(C.W[i]["w"] for i in ref)})
            ranges[lid] = [(U[i][0], U[i][-1]) for i in sorted(g["members"], key=lambda i: U[i][0])]
        extra = {"mode": "no-script",
                 "utterances": [{"w0": u[0], "w1": u[-1], "text": " ".join(C.W[i]["w"] for i in u)} for u in U],
                 "asides": [{"w0": U[i][0], "w1": U[i][-1], "text": " ".join(C.W[j]["w"] for j in U[i])} for i in asides],
                 "false_starts": [{"line": f"L{k + 1}", "text": " ".join(C.W[j]["w"] for j in U[i])} for k, g in enumerate(G) for i in g["false_starts"]]}
        print(f"no script: {len(U)} utterances -> {len(lines)} lines, {len(asides)} aside(s), "
              f"{sum(len(g['false_starts']) for g in G)} false start(s)")
    # two neighbour lines that open with the same 5+ words and then differ are often ALTERNATIVES (two calls to action: "If you wanna use
    # it, comment ..." / "If you wanna use it, just go to the App Store ..."). Both stay in; the flag lets a later stage (or the user)
    # keep one. One way: keep both in the cut and drop one per platform (the App Store line out for Instagram).
    for k in range(len(lines) - 1):
        ta, tb = toks(lines[k]["text"]), toks(lines[k + 1]["text"])
        m = 0
        while m < min(len(ta), len(tb)) and ta[m] == tb[m]:
            m += 1
        if m >= 5 and difflib.SequenceMatcher(None, ta, tb, autojunk=False).ratio() < 0.72:
            lines[k]["alternative_of"] = lines[k + 1]["id"]; lines[k + 1]["alternative_of"] = lines[k]["id"]
            print(f"{lines[k]['id']} and {lines[k + 1]['id']} open the same way ({m} words) and then differ: maybe alternatives (both kept)")
    res = pick(C, lines, ranges, lines[0]["id"] if lines else None, old)
    out = {"source": os.path.abspath(C.src), "fps": C.D["fps"], "words": os.path.abspath(a.words), **extra, "lines": lines, "takes": res}
    save_json(out, a.out)
    print(f"-> {a.out}")


if __name__ == "__main__":
    main()
