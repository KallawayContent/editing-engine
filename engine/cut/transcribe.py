"""transcribe.py RAW_VIDEO OUT_DIR [--model GGML.bin] [--aligner w2v-base|w2v-large|mms] [--lang en] [--no-prompt]
RAW TALKING-HEAD VIDEO -> EVERY WORD WITH EXACT TIMES (free and local; no Deepgram, no paid API).

Steps:
1. probe: the file's real frame rate, duration, VFR flag.
2. audio: 16 kHz mono (OUT_DIR/audio16k.wav).
3. Silero VAD: where a voice is (OUT_DIR/vad.json). Used to find speech that whisper left out.
4. whisper.cpp (whisper-cli, large-v3-turbo), two passes over the whole file (about 5 s each for 90 s of audio on an M-series Mac):
   - the CONTEXT pass with a verbatim prompt ("Um, so, uh, I- I was..."): punctuation, sentence ends, and the false starts ("start-");
   - the NO-CONTEXT pass (-mc 0): it keeps a line said twice that a context pass can drop. A run of 2+ words that only this pass has
     goes into the word list at its place.
   (Measured on a test recording: with no prompt and with context, whisper dropped both false starts; with -mc 0 it lost the punctuation.)
5. Forced alignment (CTC, torchaudio forced_align) of all the words over the WHOLE recording in one pass (the emissions in 20 s windows):
   exact word starts and ends. Whisper's own word times are 0.34 s off on average (2.5 s at worst on a test recording), so they are not used.
5b. Phantom text: a whisper segment over silence (Silero hears voice in < 20 % of it, its aligned words hold < 0.15 s of voice) is
   dropped (for example "Thank you." over the room tone at the end of a recording, a known whisper failure), and the alignment runs again.
6. Coverage repair: each VAD voice region of 0.4 s or more with no aligned word is transcribed again on its own (padded with silence),
   the new words go in, and the alignment runs again.
7. Onset refinement: a word after a pause starts at the voice onset just before the aligned start (a CTC aligner starts a first word
   late: one measured "I" started 0.11 s late); a word before a pause ends where the voice really stops (a soft "-ing", a final "s",
   a sibilant tail). A word inside connected speech moves to the nearest clear onset within 0.05 s (a small window: the aligner is
   already close).

Output OUT_DIR/words.json:
  {"source", "fps": "30/1", "fps_float", "vfr", "duration", "aligner", "whisper_model",
   "words": [{"i", "w", "start", "end", "start_f", "end_f", "p" (whisper probability), "fa_score" (aligner probability),
              "start_fa", "end_fa", "start_wh", "end_wh", "seg" (whisper segment), "pass" ("context" | "no-context" | "repair"), "snap" (s moved by the onset refinement),
              "sentence_end"}],
   "vad": [[start, end], ...], "uncovered": [{"start", "end", "guess"}] (voice with no word after the repair: a stumble, a long vowel,
   a breath; "guess" = what whisper heard there alone)}
Times are seconds in the SOURCE; start_f / end_f are frames at the file's real rate (start floored, end ceiled).

The forced aligner, the onset refinement, the Silero VAD step, the first-word walk-back and the sibilant tail were first written for a
Deepgram-based pipeline; here whisper.cpp replaces Deepgram.

Models and licences:
- whisper large-v3-turbo (OpenAI weights, MIT; whisper.cpp MIT, run through pywhispercpp, MIT): commercial use OK.
  File: models/whisper/ggml-large-v3-turbo-q5_0.bin (setup downloads it from huggingface.co/ggerganov/whisper.cpp).
  whisper.cpp's own whisper-cli is used instead when it is on the PATH (the same model and the same settings).
- Aligner default w2v-base = torchaudio WAV2VEC2_ASR_BASE_960H (fairseq wav2vec 2.0, MIT; trained on LibriSpeech, CC BY 4.0): commercial
  use OK, English only. w2v-large = WAV2VEC2_ASR_LARGE_LV60K_960H (MIT): commercial OK, slower, bigger.
  mms = torchaudio MMS_FA: weights CC BY-NC 4.0 = NON-COMMERCIAL use only; many languages.
- Silero VAD v5: MIT, commercial OK.
Python: the Editing Engine Python (setup makes it).
"""
import argparse, json, os, subprocess, sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths  # noqa: E402  (the engine's folders, ffmpeg on the PATH, the certificates for model downloads)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Levels, load_audio, probe, save_json, t2f, write_wav, ends_sentence, toks  # noqa: E402

import shutil  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
WHISPER = os.environ.get("WHISPER_CLI") or shutil.which("whisper-cli")   # whisper.cpp's own program, when the user has it
DEFAULT_MODEL = paths.model("whisper", "ggml-large-v3-turbo-q5_0.bin")
SR = 16000
VERBATIM_PROMPT = "Um, so, uh, I- I was, like, gonna say... you know, I mean, hmm. Okay, so, um, let me try that again."


# ---------------------------------------------------------------------------- whisper


_PW = {}


def run_whisper_py(wav, model, out_base, lang, prompt, context=True):
    """The same two passes through pywhispercpp (whisper.cpp in Python, ready-made for Apple Silicon Macs and Windows). It writes the same
    JSON as `whisper-cli -ojf` (segments -> tokens with text, offsets in ms and p), so the rest of this tool does not change.
    whisper-cli flags -> parameters: -bs 5 -bo 5 = beam search 5 + best of 5; -mc 0 = n_max_text_ctx 0; --prompt = initial_prompt."""
    import _pywhispercpp as pw
    from pywhispercpp.model import Model
    if model not in _PW:
        _PW[model] = Model(paths.ascii_path(model), params_sampling_strategy=1, redirect_whispercpp_logs_to=None)   # whisper.cpp: ASCII paths only on Windows
    m = _PW[model]
    params = dict(language=lang, token_timestamps=True, print_progress=False, print_realtime=False,
                  beam_search={"beam_size": 5, "patience": -1.0}, greedy={"best_of": 5})
    params["initial_prompt"] = prompt or ""
    params["n_max_text_ctx"] = 16384 if context else 0
    m.transcribe(wav, **params)
    ctx = m._ctx
    J = {"transcription": []}
    for i in range(pw.whisper_full_n_segments(ctx)):
        toks_ = []
        for j in range(pw.whisper_full_n_tokens(ctx, i)):
            d = pw.whisper_full_get_token_data(ctx, i, j)
            tx = pw.whisper_full_get_token_text(ctx, i, j)
            if isinstance(tx, bytes):
                tx = tx.decode("utf-8", "replace")
            toks_.append({"text": tx, "offsets": {"from": int(d.t0) * 10, "to": int(d.t1) * 10}, "p": float(d.p)})
        st = pw.whisper_full_get_segment_text(ctx, i)
        J["transcription"].append({"text": st.decode("utf-8", "replace") if isinstance(st, bytes) else st, "tokens": toks_,
                                   "offsets": {"from": pw.whisper_full_get_segment_t0(ctx, i) * 10,
                                               "to": pw.whisper_full_get_segment_t1(ctx, i) * 10}})
    with open(out_base + ".json", "w", encoding="utf-8") as f:
        json.dump(J, f, ensure_ascii=False)
    return J


def run_whisper(wav, model, out_base, lang, prompt, context=True):
    if not os.path.exists(model):
        raise SystemExit(f"no whisper model at {model}: run the Editing Engine setup again (it downloads the model)")
    if not WHISPER:
        return run_whisper_py(wav, model, out_base, lang, prompt, context)
    cmd = [WHISPER, "-m", model, "-f", wav, "-l", lang, "-oj", "-ojf", "-of", out_base, "-np", "-bs", "5", "-bo", "5"]
    if prompt:
        cmd += ["--prompt", prompt]
    if not context:
        cmd += ["-mc", "0"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode or not os.path.exists(out_base + ".json"):
        raise SystemExit("whisper-cli failed: " + r.stderr[-1500:])
    with open(out_base + ".json", encoding="utf-8", errors="replace") as f:
        return json.load(f)


def whisper_words(J, seg_offset=0, t_offset=0.0):
    """Words from whisper.cpp's full JSON: a token that starts with a space starts a new word; a token without one (punctuation, the rest
    of a long word) joins the word before it. Times = the token offsets (ms; rough: 0.3 s off on average). p = the mean token probability."""
    words = []
    for si, seg in enumerate(J.get("transcription", [])):
        cur = None
        for tk in seg.get("tokens", []):
            tx = tk.get("text", "")
            if tx.startswith("[_") or tx.startswith("<|"):
                continue
            t0, t1 = tk["offsets"]["from"] / 1000 + t_offset, tk["offsets"]["to"] / 1000 + t_offset
            if cur is None or tx.startswith(" "):
                if cur is not None and cur["w"].strip():
                    words.append(cur)
                cur = {"w": tx.strip(), "start_wh": t0, "end_wh": t1, "ps": [tk.get("p", 1.0)], "seg": si + seg_offset}
            else:
                cur["w"] += tx; cur["end_wh"] = max(cur["end_wh"], t1); cur["ps"].append(tk.get("p", 1.0))
        if cur is not None and cur["w"].strip():
            words.append(cur)
    out = []
    for w in words:
        w["w"] = w["w"].strip()
        if not any(ch.isalnum() for ch in w["w"]):   # a lone punctuation token: give it to the word before
            if out:
                out[-1]["w"] += w["w"]
            continue
        w["p"] = round(float(np.mean(w.pop("ps"))), 3)
        out.append(w)
    return out


def merge_passes(A, B):
    """A = the verbatim pass WITH context (punctuation, sentence ends); B = the pass with no context (-mc 0: it keeps a repeated line or a
    false start that the context pass can drop). Every run of 2+ words that B has and A lacks is put into A at its place in the word order
    (when B's rough times sit between A's neighbours, +-1.5 s)."""
    import difflib
    ta = [" ".join(toks(w["w"])) for w in A]; tb = [" ".join(toks(w["w"])) for w in B]
    out, added = [], []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ta, tb, autojunk=False).get_opcodes():
        out.extend(A[i1:i2])
        if op == "insert":
            extra = B[j1:j2]
            if len(extra) < 2:
                continue
            lo = A[i1 - 1]["start_wh"] - 1.5 if i1 else -9
            hi = A[i2]["end_wh"] + 1.5 if i2 < len(A) else 9e9
            if lo <= extra[0]["start_wh"] and extra[-1]["end_wh"] <= hi:
                for w in extra:
                    w["pass"] = "no-context"
                out.extend(extra); added.append(" ".join(w["w"] for w in extra))
    return out, added


# ---------------------------------------------------------------------------- VAD


def _silero_model():
    """silero-vad's model, read from its bytes: torch.jit.load cannot open a path with letters outside ASCII on Windows."""
    import io
    import silero_vad
    import torch
    p = os.path.join(os.path.dirname(silero_vad.__file__), "data", "silero_vad.jit")
    if not os.path.exists(p):
        return silero_vad.load_silero_vad()
    m = torch.jit.load(io.BytesIO(paths.read_bytes(p)), map_location="cpu")
    m.eval()
    return m


def silero(x):
    import torch
    from silero_vad import get_speech_timestamps
    ts = get_speech_timestamps(torch.from_numpy(x.copy()), _silero_model(), sampling_rate=SR, return_seconds=True,
                               min_silence_duration_ms=100, speech_pad_ms=30, threshold=0.35)
    return [[round(t["start"], 3), round(t["end"], 3)] for t in ts]


def uncovered(vad, words, min_len=0.4, slack=0.15):
    """VAD speech stretches of min_len s or more that no word covers (whisper times, with slack on both sides)."""
    spans = sorted((w["start_wh"] - slack, w["end_wh"] + slack) for w in words)
    out = []
    for a, b in vad:
        cur = a
        for s, e in spans:
            if e <= cur or s >= b:
                continue
            if s - cur >= min_len:
                out.append([round(cur, 3), round(s, 3)])
            cur = max(cur, e)
        if b - cur >= min_len:
            out.append([round(cur, 3), round(b, 3)])
    return out


# ---------------------------------------------------------------------------- aligner

NUM = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine",
       "%": " percent", "&": " and"}


class Aligner:
    """CTC forced alignment over the WHOLE recording: the model's emissions are computed in 20 s windows (1 s of context on each side,
    20 ms frames) and joined; then one Viterbi pass places every word in order. Whisper's rough times are not used, so a word that whisper
    timed 2 s wrong is still placed right. A word the model cannot spell (a symbol) is skipped and gets times from its neighbours."""
    WIN, CTX, STEP = 20.0, 1.0, 0.02

    def __init__(self, kind):
        import torch, torchaudio
        self.torch, self.F, self.kind = torch, torchaudio.functional, kind
        if kind == "mms":
            b = torchaudio.pipelines.MMS_FA
            self.model = b.get_model(with_star=False)
            self.dict = b.get_dict(star=None)
            self.upper = False
        else:
            b = torchaudio.pipelines.WAV2VEC2_ASR_BASE_960H if kind == "w2v-base" else torchaudio.pipelines.WAV2VEC2_ASR_LARGE_LV60K_960H
            self.model = b.get_model()
            self.dict = {c: i for i, c in enumerate(b.get_labels())}
            self.upper = True
        self.model.eval()
        self.sep = self.dict.get("|")
        self.blank = 0

    def norm(self, w):
        w = w.lower().replace("’", "'")
        w = "".join(NUM.get(ch, ch) for ch in w)
        w = "".join(ch for ch in w if ch.isalpha() or ch == "'").strip("'")
        if self.kind == "mms":
            w = w.replace("'", "")
        if self.upper:
            w = w.upper()
        return w if w and all(ch in self.dict for ch in w) else None

    def emissions(self, x):
        torch = self.torch
        n = len(x); dur = n / SR
        nf = int(np.ceil(dur / self.STEP))
        E = None
        t = 0.0
        while t < dur:
            a0 = max(0.0, t - self.CTX); a1 = min(dur, t + self.WIN + self.CTX)
            seg = x[int(a0 * SR):int(a1 * SR)]
            with torch.inference_mode():
                em, _ = self.model(torch.from_numpy(seg.copy())[None])
                em = torch.log_softmax(em, dim=-1)[0]
            if E is None:
                E = torch.full((nf, em.size(1)), -1e4); E[:, self.blank] = 0.0
            ratio = (len(seg) / SR) / em.size(0)
            k0, k1 = int(round(t / self.STEP)), min(nf, int(round(min(dur, t + self.WIN) / self.STEP)))
            ks = np.arange(k0, k1)
            js = np.clip(np.round((ks * self.STEP - a0) / ratio).astype(int), 0, em.size(0) - 1)
            E[k0:k1] = em[js]
            t += self.WIN
        return E

    def align(self, x, words):
        """x: the whole recording (16 kHz). Returns [(start_s, end_s, score) or None] per word."""
        torch = self.torch
        E = self.emissions(x)
        toks_ = [self.norm(w) for w in words]
        keep = [i for i, t in enumerate(toks_) if t]
        targets, owner = [], []
        for n, i in enumerate(keep):
            if n and self.sep is not None:
                targets.append(self.sep); owner.append(-1)
            for ch in toks_[i]:
                targets.append(self.dict[ch]); owner.append(i)
        res = [None] * len(words)
        if not targets or len(targets) > E.size(0):
            return res
        ali, sc = self.F.forced_align(E[None], torch.tensor([targets], dtype=torch.int32), blank=self.blank)
        spans = self.F.merge_tokens(ali[0], sc[0].exp())
        acc = {}
        for sp, ow in zip(spans, owner):
            if ow < 0:
                continue
            a = acc.setdefault(ow, [sp.start, sp.end, [], []])
            a[0] = min(a[0], sp.start); a[1] = max(a[1], sp.end); a[2].append(float(sp.score)); a[3].append((sp.start + sp.end) / 2 * self.STEP)
        for i, (s, e, scs, cen) in acc.items():
            res[i] = (s * self.STEP, e * self.STEP, float(np.mean(scs)), cen)
        return res


# ---------------------------------------------------------------------------- refinement


def refine(words, L, max_back=0.25, max_fwd=0.35):
    """1. A word stretched over silence is trimmed to its voice (a CTC aligner once held "this," over a 2 s pause). When the stretch holds
       two voice islands, the word takes the island that holds most of its letters.
    2. A word after a pause starts at the voice onset just before it: back over frames louder than the soft line (the speaker's median - 13 dB);
       for an unvoiced first sound (s, f, h, t, p, k, c, x, z) the hiss counts too. A breath before the word does not count.
    3. A word inside connected speech moves to the nearest clear onset within 0.05 s.
    4. A word before a pause ends where the voice really stops (a soft ending, a final "s", the release of a final stop "k" / "t")."""
    n = len(words)
    flux = onset_flux(L)
    for k, w in enumerate(words):
        s, e = w["start_fa"], w["end_fa"]
        if s is None:
            continue
        live = [bool(L.speech[i] or L.db[i] >= L.soft) for i in range(L.i(s), min(L.n, L.i(e) + 1))]
        runs, k0 = [], None
        for q, v in enumerate(live + [True]):
            if not v and k0 is None:
                k0 = q
            elif v and k0 is not None:
                if (q - k0) * L.STEP >= 0.15:
                    runs.append((k0, q))
                k0 = None
        if any(live):
            base = L.i(s)
            # the voice islands inside the word span (live stretches split by 0.15 s or more of silence); the word = the island that holds
            # most of its letters (the aligner's letter centres). In one recording the aligner held "Thank" from the end of the word
            # before it over 1.4 s of silence to the real "Thank"; the first island was the tail of the word before.
            isl, cur = [], None
            for q, v in enumerate(live):
                if v and cur is None:
                    cur = q
                if v:
                    last_v = q
                if not v and cur is not None and any(r[0] <= q < r[1] for r in runs):
                    isl.append((cur, last_v + 1)); cur = None
            if cur is not None:
                isl.append((cur, last_v + 1))
            if len(isl) > 1:
                chars = w.get("_chars") or []
                best = max(isl, key=lambda r: (sum(1 for c in chars if (base + r[0]) * L.STEP - 0.03 <= c <= (base + r[1]) * L.STEP + 0.03), r[1] - r[0]))
                s, e = (base + best[0]) * L.STEP, (base + best[1]) * L.STEP
            elif isl:
                if isl[0][0] * L.STEP > 0.12:       # the span starts on 0.12 s or more of silence: the word starts at its voice
                    s = (base + isl[0][0]) * L.STEP
                if (L.i(e) - base) - isl[0][1] > 15:   # it ends on 0.15 s or more of silence: the word ends where its voice ends
                    e = (base + isl[0][1]) * L.STEP
        prev_end = words[k - 1]["end"] if k and words[k - 1].get("end") is not None else -1.0
        next_start = words[k + 1]["start_fa"] if k + 1 < n and words[k + 1]["start_fa"] is not None else L.n * L.STEP
        snap = None
        if s - prev_end > 0.08:
            fric = w["w"].lower().lstrip("'\"(")[:1] in set("sfhctpkxz")
            t, quiet, start = s, 0.0, s
            floor = max(prev_end + 0.02, s - max_back)
            while t - L.STEP >= floor and quiet < 0.06:
                t -= L.STEP; i = L.i(t)
                if L.db[i] >= L.soft or (fric and L.speech[i]):
                    quiet, start = 0.0, t
                else:
                    quiet += L.STEP
            if start < s - 0.005:
                snap = round(start - s, 3); s = start
        else:
            lo = max(L.i(s - 0.05), L.i(words[k - 1]["start"] + 0.067) if k else 0); hi = L.i(s + 0.05)
            if hi > lo:
                j = lo + int(np.argmax(flux[lo:hi]))
                rise = L.db[min(j + 3, L.n - 1)] - L.db[max(j - 2, 0)]
                if flux[j] > 0.35 and rise > 3 and abs(j * L.STEP - s) > 0.015:
                    snap = round(j * L.STEP - s, 3); s = j * L.STEP
        if next_start - e > 0.08:
            # a word before a pause: its end starts from its LAST live frame (a CTC end can sit 0.1 s into the silence after it), then
            # walks on over a soft ending
            lv = [i for i in range(L.i(s), min(L.n, L.i(e) + 1)) if L.speech[i] or L.db[i] >= L.soft]
            if lv and e - (lv[-1] + 1) * L.STEP > 0.02:
                e = max(s + 0.03, (lv[-1] + 1) * L.STEP)
            # a word that ends on a stop (k, t, p, d, g, b) has a silent closure before its release burst (a measured "seek": 60 ms of
            # silence, then the "k" at -31 dB): a dip up to 0.10 s does not end it (an older timeline builder used 100 ms too)
            stop_end = w["w"].lower().rstrip(".,!?;:\"')…-")[-1:] in set("ktpdgb")
            gap_ok = 0.10 if stop_end else 0.04
            t, quiet, end = e, 0.0, e
            ceil_ = min(next_start - 0.02, e + max_fwd)
            while t + L.STEP <= ceil_ and quiet < gap_ok:
                i = L.i(t)
                if L.speech[i] or L.db[i] >= L.soft:
                    quiet, end = 0.0, t + L.STEP
                else:
                    quiet += L.STEP
                t += L.STEP
            e = max(e, end)
        w["start"], w["end"], w["snap"] = round(s, 3), round(max(e, s + 0.03), 3), snap
    return words


def onset_flux(L):
    """a simple onset strength on the 10 ms frames: the positive change of the level and of the high band, normalised."""
    d = np.diff(L.db, prepend=L.db[0]); h = np.diff(L.hdb, prepend=L.hdb[0])
    f = np.clip(d, 0, None) + 0.5 * np.clip(h, 0, None)
    f = np.convolve(f, np.ones(2) / 2, "same")
    return f / (np.percentile(f, 99) + 1e-9)


# ---------------------------------------------------------------------------- main


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("src"); ap.add_argument("out_dir")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--aligner", default="w2v-base", choices=["w2v-base", "w2v-large", "mms"])
    ap.add_argument("--lang", default="en")
    ap.add_argument("--no-prompt", action="store_true", help="no verbatim prompt (whisper then cleans up fillers and restarts)")
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    if not os.path.exists(a.model):
        raise SystemExit(f"no whisper model at {a.model}: download ggml-large-v3-turbo-q5_0.bin from huggingface.co/ggerganov/whisper.cpp")
    info = probe(a.src)
    if not info["has_audio"]:
        raise SystemExit("the file has no audio track")
    print(f"source: {info['fps_str']} fps ({info['fps_float']:.3f}), {info['duration']:.2f} s" + ("  WARNING: variable frame rate" if info["vfr"] else ""))
    x = load_audio(a.src, SR)
    wav = os.path.join(a.out_dir, "audio16k.wav"); write_wav(wav, x, SR)
    dur = len(x) / SR
    L = Levels(x, SR)
    print(f"levels: room tone {L.room:.1f} dB, speech {L.speech_level:.1f} dB, speech line {L.thr:.1f} dB")

    vad = silero(x)
    save_json(vad, os.path.join(a.out_dir, "vad.json"))
    print(f"VAD: {len(vad)} speech regions, {sum(e - s for s, e in vad):.1f} s of voice")

    prompt = None if a.no_prompt else VERBATIM_PROMPT
    wdir = os.path.join(a.out_dir, "whisper"); os.makedirs(wdir, exist_ok=True)
    JA = run_whisper(wav, a.model, os.path.join(wdir, "pass_context"), a.lang, prompt, context=True)
    JB = run_whisper(wav, a.model, os.path.join(wdir, "pass_nocontext"), a.lang, prompt, context=False)
    A, B = whisper_words(JA), whisper_words(JB, seg_offset=500)
    for w in A:
        w["pass"] = "context"
    words, added = merge_passes(A, B)
    print(f"whisper: {len(A)} words (context pass), {len(B)} words (no-context pass); added from the no-context pass: {added or 'none'}")

    AL = Aligner(a.aligner)

    def align_all(words):
        res = AL.align(x, [w["w"] for w in words])
        for w, r in zip(words, res):
            w["start_fa"], w["end_fa"], w["fa_score"] = (round(r[0], 3), round(r[1], 3), round(r[2], 3)) if r else (None, None, 0.0)
            w["_chars"] = r[3] if r else []
        # a word the aligner could not place (a symbol): between its neighbours
        for k, w in enumerate(words):
            if w["start_fa"] is None:
                lo = next((words[j]["end_fa"] for j in range(k - 1, -1, -1) if words[j]["start_fa"] is not None), 0.0)
                hi = next((words[j]["start_fa"] for j in range(k + 1, len(words)) if words[j].get("start_fa") is not None), dur)
                w["start_fa"] = round(lo, 3); w["end_fa"] = round(max(lo + 0.03, min(hi, lo + 0.3)), 3)

    def align_refine(words):
        align_all(words)
        for w in words:
            w["start"], w["end"] = None, None
            w.setdefault("p", None)
        refine(words, L)

    align_refine(words)
    # 5b. PHANTOM SEGMENTS: whisper writes text over silence (in one recording "Thank you." after the last line, over 1.4 s of room tone).
    # A whisper segment is dropped when Silero hears voice in less than 20 % of its time AND its aligned words hold less than 0.15 s of
    # voice in all. Then the alignment runs again without it (the aligner had put "Thank" on the soft end of the word before).
    def live_s(w):
        return sum(1 for i in range(L.i(w["start"]), L.i(w["end"])) if L.speech[i] or L.db[i] >= L.soft) * L.STEP

    phantoms = []
    for sg in sorted({w["seg"] for w in words}):
        ws_ = [w for w in words if w["seg"] == sg]
        t0, t1 = min(w["start_wh"] for w in ws_), max(w["end_wh"] for w in ws_)
        cov = sum(max(0.0, min(b, t1) - max(a_, t0)) for a_, b in vad) / max(0.05, t1 - t0)
        if cov < 0.2 and sum(live_s(w) for w in ws_) < 0.15:
            phantoms.append({"text": " ".join(w["w"] for w in ws_), "whisper_time": [round(t0, 2), round(t1, 2)], "vad_cover": round(cov, 2)})
            words = [w for w in words if w["seg"] != sg]
    if phantoms:
        print(f"phantom text dropped (whisper text over silence): {[p_['text'] for p_ in phantoms]}")
        align_refine(words)
    # 6. coverage repair: voice (VAD) of 0.4 s or more with no word -> whisper on that piece alone (padded with silence to 2 s). A piece
    # that gives 2+ words is speech whisper left out (a repeated line, a false start): the words go in and the alignment runs again. A
    # piece that gives one word or none stays in "uncovered" with whisper's guess (a breath, a laugh: once whisper named an inhale "And...").
    def gaps_now():
        return uncovered(vad, [dict(w, start_wh=w["start"], end_wh=w["end"]) for w in words], min_len=0.25, slack=0.05)

    added, guesses = [], {}
    for gi, (g0, g1) in enumerate(gaps_now()):
        if g1 - g0 < 0.4:
            continue
        o0, o1 = max(0.0, g0 - 0.15), min(dur, g1 + 0.15)
        piece = x[int(o0 * SR):int(o1 * SR)]
        pad = np.zeros(int(max(0.0, 2.0 - len(piece) / SR) / 2 * SR) + int(0.3 * SR), dtype=np.float32)
        gw = os.path.join(wdir, f"gap{gi}.wav"); write_wav(gw, np.concatenate([pad, piece, pad]), SR)
        J2 = run_whisper(gw, a.model, os.path.join(wdir, f"gap{gi}"), a.lang, prompt, context=False)
        new = whisper_words(J2, seg_offset=1000 + gi, t_offset=o0 - len(pad) / SR)
        if len(new) >= 2:
            for w in new:
                w["pass"] = "repair"
            added.append(f"{g0:.2f}-{g1:.2f} s: {' '.join(w['w'] for w in new)}")
            words += new
        else:
            guesses[(g0, g1)] = " ".join(w["w"] for w in new)
    if added:
        words.sort(key=lambda w: w["start"] if w.get("start") is not None else w["start_wh"])
        align_refine(words)
    print(f"coverage repair: added {added or 'nothing'}" + (f"; one-word guesses not added: {list(guesses.values())}" if guesses else ""))

    fps = info["fps"]
    for i, w in enumerate(words):
        w["i"] = i
        w["start_f"], w["end_f"] = t2f(w["start"], fps, "floor"), t2f(w["end"], fps, "ceil")
        w["sentence_end"] = ends_sentence(w["w"])
    left = [{"start": g0, "end": g1, "guess": next((v for (h0, h1), v in guesses.items() if h0 < g1 and g0 < h1), None)}
            for g0, g1 in gaps_now()]
    for w in words:
        w.pop("_chars", None)
    order = ["i", "w", "start", "end", "start_f", "end_f", "p", "fa_score", "start_fa", "end_fa", "start_wh", "end_wh", "seg", "pass", "snap", "sentence_end"]
    out = {"source": os.path.abspath(a.src), "fps": info["fps_str"], "fps_float": info["fps_float"], "vfr": info["vfr"],
           "duration": round(info["duration"], 4), "audio_sr": info["audio_sr"], "whisper_model": os.path.basename(a.model),
           "aligner": a.aligner, "verbatim_prompt": prompt is not None,
           "levels": {"room_db": round(L.room, 1), "speech_db": round(L.speech_level, 1), "speech_line_db": round(L.thr, 1)},
           "words": [{k: w.get(k) for k in order} for w in words], "vad": vad, "uncovered": left, "phantoms": phantoms}
    save_json(out, os.path.join(a.out_dir, "words.json"))
    fa = np.array([w["fa_score"] for w in words])
    wh = np.array([w["start_fa"] - w["start_wh"] for w in words])
    print(f"aligned {int((fa > 0).sum())}/{len(words)} words (mean aligner probability {fa[fa > 0].mean():.2f}); "
          f"aligner vs whisper start: median {np.median(wh):+.3f} s, mean |diff| {np.abs(wh).mean():.3f} s")
    print(f"voice with no word after the repair: {len(left)} region(s)" + "".join(f"\n  {u['start']:.2f}-{u['end']:.2f} s  {u['guess'] or ''}" for u in left[:20]))
    print(f"-> {os.path.join(a.out_dir, 'words.json')}")


if __name__ == "__main__":
    main()
