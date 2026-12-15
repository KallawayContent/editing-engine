"""common.py -- shared helpers for the cut stage (engine/cut). Not a CLI.

What is in it:
- probe(src): the file's REAL frame rate (read it from the file, never assume it), duration, VFR flag, audio sample rate.
- load_audio(src, sr): mono float32 audio through ffmpeg.
- Levels(x, sr): 10 ms levels, a high-band level, and the SPEECH / SILENCE mask measured against the recording's own room tone
  (the rules: a soft word ending, an "s", an "-ing" or the "m" of "November" counts as speech; a breath at room level does not).
- toks(text): the word normaliser for comparing takes with a script (contractions out, punctuation out, "wanna" = "want to").
- frame helpers: on-grid times as Fractions, so 29.97 fps (30000/1001) stays exact.

Python: the Editing Engine Python (numpy, scipy, torch, torchaudio, silero-vad, opencv-python-headless). No model in this file.
"""
import json, re, subprocess
from fractions import Fraction

import numpy as np

# ---------------------------------------------------------------------------- probe


def probe(src):
    """The file's video frame rate (a Fraction), its duration, and whether it is variable frame rate (VFR).
    r_frame_rate = the stream's base rate; avg_frame_rate = frames / duration. They differ on a VFR phone file."""
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "stream=index,codec_type,r_frame_rate,avg_frame_rate,nb_frames,sample_rate,channels,width,height:format=duration",
                          "-of", "json", src], capture_output=True, text=True, check=True).stdout
    J = json.loads(out)
    v = next((s for s in J["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in J["streams"] if s["codec_type"] == "audio"), None)
    dur = float(J["format"]["duration"])
    info = {"duration": dur, "has_audio": a is not None, "audio_sr": int(a["sample_rate"]) if a else None,
            "audio_channels": int(a["channels"]) if a else None}
    if v is None:
        info.update(fps=None, fps_str=None, vfr=False, width=None, height=None)
        return info
    r = Fraction(v["r_frame_rate"]) if v.get("r_frame_rate", "0/0") != "0/0" else None
    av = Fraction(v["avg_frame_rate"]) if v.get("avg_frame_rate", "0/0") != "0/0" else None
    fps = r or av
    # VFR: the average rate is more than 0.5 % away from the base rate (an iPhone file at "30" that drops frames)
    vfr = bool(r and av and abs(float(av) / float(r) - 1) > 0.005)
    # a base rate like 2997/100 is really 30000/1001: snap to the NTSC rate when it is that close (A6: 2997/125 was 23.976)
    for ntsc in (Fraction(24000, 1001), Fraction(30000, 1001), Fraction(60000, 1001)):
        if abs(float(fps) - float(ntsc)) < 0.002:
            fps = ntsc
    info.update(fps=fps, fps_str=f"{fps.numerator}/{fps.denominator}", fps_float=float(fps), vfr=vfr,
                avg_fps_str=str(v.get("avg_frame_rate")), width=v.get("width"), height=v.get("height"),
                nb_frames=int(v["nb_frames"]) if v.get("nb_frames", "").isdigit() else None)
    return info


def fps_of(d):
    """Fraction from a JSON field like "30/1" or "30000/1001"."""
    return Fraction(d["fps"]) if isinstance(d.get("fps"), str) else Fraction(d["fps"]).limit_denominator(1001)


def t2f(t, fps, how="round"):
    x = t * float(fps)
    if how == "floor":
        return int(np.floor(x + 1e-6))
    if how == "ceil":
        return int(np.ceil(x - 1e-6))
    return int(round(x))


def f2t(f, fps):
    return float(Fraction(f) / fps)


# ---------------------------------------------------------------------------- audio


def load_audio(src, sr=16000):
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", src, "-vn", "-f", "f32le", "-ac", "1", "-ar", str(sr), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype="<f4").astype(np.float32)


def write_wav(path, x, sr):
    """16-bit PCM mono WAV."""
    import wave
    y = np.clip(np.asarray(x, dtype=np.float64), -1, 1)
    w = wave.open(path, "wb")
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes((y * 32767).astype("<i2").tobytes())
    w.close()


class Levels:
    """10 ms levels of a recording and its speech mask.
    speech = level >= room tone + 12 dB, OR high band >= its room tone + 10 dB in a run of 0.20 s or less that touches a loud frame,
    then a 50 ms majority vote (measured on several real recordings; the short-run limit keeps a breath out of speech). In a noisy room
    (the room tone close to the speech level) the level line is pulled down to 20 dB under the speech level, but never under the room
    tone + 6 dB."""
    STEP = 0.01

    def __init__(self, x, sr):
        self.x, self.sr = x, sr
        win = int(sr * self.STEP); self.win = win
        n = len(x) // win; self.n = n
        fr = x[:n * win].reshape(n, win).astype(np.float64)
        self.db = 20 * np.log10(np.sqrt((fr ** 2).mean(1)) + 1e-9)
        h = np.diff(np.diff(x.astype(np.float64))); h = np.pad(h, (2, 0))
        self.hdb = 20 * np.log10(np.sqrt((h[:n * win].reshape(n, win) ** 2).mean(1)) + 1e-9)
        self.room = float(np.percentile(self.db, 10))
        self.hroom = float(np.percentile(self.hdb, 10))
        live = self.db[self.db > self.room + 6]
        self.speech_level = float(np.percentile(live, 90)) if len(live) else float(np.percentile(self.db, 90))
        self.thr = max(self.room + 6, min(self.room + 12, self.speech_level - 20))
        self.hthr = self.hroom + 10
        core = self.db >= self.thr
        hf = (self.hdb >= self.hthr) & ~core
        # A HIGH-BAND-ONLY run (an "s", "sh", "f", the hiss of "-ce") is speech only when it is short (0.20 s or less) and touches a loud
        # frame. A longer one is a breath or a rustle (measured on a test recording: a 1.2 s inhale after "completion." is -57 dB with its
        # high band 22 dB over the room; a mask made on an already cut voice would call it speech on a raw recording).
        sp = core.copy()
        k = 0
        while k < n:
            if hf[k]:
                j = k
                while j < n and hf[j]:
                    j += 1
                touches = (k > 0 and core[k - 1]) or (j < n and core[j])
                if touches and (j - k) * self.STEP <= 0.20:
                    sp[k:j] = True
                k = j
            else:
                k += 1
        self.speech = np.convolve(sp.astype(float), np.ones(5), "same") >= 3
        self.median = float(np.median(self.db[self.speech])) if self.speech.any() else float(np.median(self.db))
        self.soft = self.median - 13          # a soft word ending is louder than this (measured on a soft "productive")

    def i(self, t):
        return int(np.clip(int(t / self.STEP + 1e-6), 0, self.n - 1))

    def level(self, t0, t1):
        a, b = self.i(t0), max(self.i(t0) + 1, self.i(t1))
        return float(20 * np.log10(np.sqrt(np.mean(10 ** (self.db[a:b] / 10))) + 1e-9)) if b > a else -99.0

    def voiced(self, t, win=0.04):
        """True when the 40 ms at t has a pitch (autocorrelation peak > 0.5 at 60-400 Hz): a voice, not a hiss or a click."""
        a = int(t * self.sr); seg = self.x[a:a + int(win * self.sr)].astype(np.float64)
        if len(seg) < int(win * self.sr * 0.9):
            return False
        seg = seg - seg.mean()
        ac = np.correlate(seg, seg, "full")[len(seg) - 1:]
        if ac[0] <= 0:
            return False
        ac = ac / ac[0]
        return bool(ac[int(self.sr / 400):int(self.sr / 60)].max() > 0.5)

    def hf_ratio(self, t0, t1):
        """share of the energy above 3 kHz (a breath or an "s" is high; a vowel is low)."""
        a = self.x[int(t0 * self.sr):int(t1 * self.sr)].astype(np.float64)
        if len(a) < 64:
            return 0.0
        F = np.abs(np.fft.rfft(a * np.hanning(len(a)))) ** 2; f = np.fft.rfftfreq(len(a), 1 / self.sr)
        return float(F[f > 3000].sum() / (F.sum() + 1e-12))


# ---------------------------------------------------------------------------- words

CONTR = {"you're": "you are", "it's": "it is", "that's": "that is", "you've": "you have", "i'm": "i am",
         "don't": "do not", "we're": "we are", "they're": "they are", "i've": "i have", "can't": "can not", "cannot": "can not",
         "won't": "will not", "isn't": "is not", "there's": "there is", "what's": "what is", "i'll": "i will",
         "you'll": "you will", "til": "till", "until": "till", "dm": "send",
         "wanna": "want to", "gonna": "going to", "gotta": "got to", "here's": "here is", "where's": "where is",
         "let's": "let us", "didn't": "did not", "doesn't": "does not", "wasn't": "was not", "aren't": "are not",
         "i'd": "i would", "you'd": "you would", "ok": "okay", "percent": "%"}
FILLER = {"um", "uh", "uhm", "umm", "er", "erm", "ah", "hmm", "mm", "mhm"}
JOINING = {"and", "so", "then", "but", "because", "or", "cause"}
STOP = {"the", "a", "an", "this", "that", "it", "is", "are", "be", "to", "of", "and", "so", "if", "you", "your",
        "will", "just", "i", "am", "have", "has", "was", "by", "in", "on", "at", "for", "my", "me", "we"}


def toks(text):
    out = []
    for w in text.lower().replace("’", "'").replace("—", " ").replace("-", " ").split():
        w = re.sub(r"[^a-z0-9'%]", "", w).strip("'")
        if not w:
            continue
        out.extend(CONTR.get(w, w).split())
    return out


def ends_sentence(word_text):
    return word_text.rstrip("\"')]").endswith((".", "!", "?", "…"))


def load_json(p):
    with open(p) as f:
        return json.load(f)


def save_json(obj, p):
    with open(p, "w") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)
