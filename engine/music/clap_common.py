"""Shared code for the CLAP sound matcher.

Models: LAION CLAP through Hugging Face transformers.
- laion/larger_clap_general  (Apache-2.0)
- laion/clap-htsat-unfused   (Apache-2.0)
The CLAP score of a pair = the mean cosine similarity of the two models.

Acoustic features (for the re-rank): active duration, the RMS envelope in dB
from the onset, the time to the peak, the spectral centroid, the peak and RMS level.
"""
import subprocess
import warnings
warnings.filterwarnings("ignore", message="n_fft=")
from pathlib import Path

import numpy as np

CLAP_SR = 48000
FEAT_VERSION = 2               # raise when features() or onset_and_end() change: the cache rebuilds
FEAT_SR = 22050
HOP = 256                      # 11.6 ms at 22050 Hz
MODELS = ("laion/larger_clap_general", "laion/clap-htsat-unfused")
AUDIO_EXT = {".wav", ".mp3", ".aif", ".aiff", ".m4a", ".flac", ".ogg", ".mp4", ".mov"}   # .mp4/.mov: some sound libraries keep sounds as videos
ENV_FLOOR = -40.0              # envelope floor in dB below the peak
ENV_LEN = 3.0                  # seconds of envelope kept for the shape check
import os as _os
import sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))); import paths  # noqa: E402
# how CLAP fills a clip shorter than 10 s: "pad" (silence) beat "repeatpad" in selftest.py
PAD_MODE = _os.environ.get("CLAP_PAD", "pad")


def decode(path, sr=CLAP_SR, max_s=60.0):
    """Decode any audio file to mono float32 with ffmpeg."""
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-t", str(max_s),
           "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    out = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


def probe_duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout
    try:
        return float(out.strip())
    except ValueError:
        return 0.0


def db(x):
    return float(20 * np.log10(x + 1e-9))


def rms_env(y, sr):
    """RMS envelope with a 23 ms window, hop HOP at FEAT_SR (scaled for other rates)."""
    hop = int(round(HOP * sr / FEAT_SR))
    win = hop * 2
    if len(y) < win:
        y = np.pad(y, (0, win - len(y)))
    n = 1 + (len(y) - win) // hop
    idx = np.arange(win)[None, :] + hop * np.arange(n)[:, None]
    return np.sqrt(np.mean(y[idx] ** 2, axis=1)), hop / sr


def onset_and_end(y, sr, floor_db=-30.0, on_db=-35.0):
    """Onset = the first frame (50 ms smoothed envelope) above peak + on_db, so a slow riser
    keeps its whole rise. End = the last frame above peak + floor_db. Returns seconds."""
    env, dt = rms_env(y, sr)
    if env.max() <= 0:
        return 0.0, len(y) / sr
    k = max(1, int(round(0.05 / dt)))
    sm = np.sqrt(np.convolve(env ** 2, np.ones(k) / k, mode="same"))
    e = 20 * np.log10(sm + 1e-9)
    pk = e.max()
    first = int(np.where(e > pk + on_db)[0][0])
    # the smoothing window starts the curve up to k/2 frames early: step forward to the raw rise
    raw = 20 * np.log10(env + 1e-9)
    j = first
    while j < len(raw) - 1 and j < first + k and raw[j] < pk + on_db:
        j += 1
    last = np.where(e > pk + floor_db)[0][-1]
    return j * dt, min(len(y) / sr, (last + 2) * dt)


def features(y, sr):
    """Acoustic features of a sound that starts near its onset."""
    import librosa
    if sr != FEAT_SR:
        y = librosa.resample(y, orig_sr=sr, target_sr=FEAT_SR)
        sr = FEAT_SR
    on, end = onset_and_end(y, sr)
    seg = y[int(on * sr):int(end * sr)]
    if len(seg) < 512:
        seg = np.pad(seg, (0, 512 - len(seg)))
    env, dt = rms_env(seg, sr)
    edb = 20 * np.log10(env + 1e-9)
    edb = np.clip(edb - edb.max(), ENV_FLOOR, 0)
    n_keep = int(ENV_LEN / dt)
    curve = np.full(n_keep, ENV_FLOOR, dtype=np.float32)
    curve[:min(n_keep, len(edb))] = edb[:n_keep]
    cen = librosa.feature.spectral_centroid(y=seg, sr=sr, n_fft=1024, hop_length=HOP)[0]
    m = min(len(cen), len(env))
    w = env[:m] > env.max() * 0.1
    centroid = float(np.median(cen[:m][w])) if w.any() else float(np.median(cen))
    active = edb > -20
    # the mean log-mel spectrum of the loud part (64 bands, 40 Hz .. 16 kHz), mean removed
    M = librosa.feature.melspectrogram(y=seg, sr=sr, n_fft=1024, hop_length=HOP, n_mels=64, fmin=40, fmax=11000)
    mm = min(M.shape[1], len(env))
    wm = env[:mm] > env.max() * 0.1
    prof = 10 * np.log10(M[:, :mm][:, wm].mean(axis=1) + 1e-10) if wm.any() else 10 * np.log10(M.mean(axis=1) + 1e-10)
    prof = np.maximum(prof, prof.max() - 60)
    prof = (prof - prof.mean()).astype(np.float32)
    return {
        "mel": prof,
        "onset_s": float(on),
        "dur_s": float(max(end - on, dt)),
        "t_peak_s": float(np.argmax(env) * dt),
        "centroid_hz": centroid,
        "peak_db": db(np.max(np.abs(seg))),
        "rms_db": db(np.sqrt(np.mean(seg[: max(1, int(len(seg)))] ** 2))),
        "active_rms_db": db(np.sqrt(np.mean(env[active] ** 2))) if active.any() else db(env.max()),
        "env": curve,
    }


class Clap:
    """Both CLAP models, on the GPU (Apple or NVIDIA) when it works, else the CPU."""

    def __init__(self, models=MODELS):
        import torch
        from transformers import ClapModel, ClapProcessor
        self.torch = torch
        dev = paths.device_name()
        self.models = []
        for name in models:
            m = ClapModel.from_pretrained(name).eval()
            p = ClapProcessor.from_pretrained(name)
            try:
                m = m.to(dev)
                self._dev = dev
            except Exception:
                m = m.to("cpu")
                self._dev = "cpu"
            self.models.append((name, m, p))
        self.device = self._dev

    def embed_text(self, texts):
        out = {}
        for name, m, p in self.models:
            inp = p.tokenizer(texts, padding=True, return_tensors="pt")
            inp = {k: v.to(m.device) for k, v in inp.items()}
            with self.torch.no_grad():
                out[name] = _unit(m.get_text_features(**inp), self.torch)
        return out

    def embed(self, waves):
        """waves: list of mono float32 arrays at 48 kHz. Returns {model: (n, d) unit vectors}."""
        out = {}
        for name, m, p in self.models:
            vecs = []
            for i in range(0, len(waves), 16):
                batch = [w[: CLAP_SR * 10] if len(w) else np.zeros(4800, np.float32) for w in waves[i:i + 16]]
                inp = p.feature_extractor(batch, sampling_rate=CLAP_SR, return_tensors="pt", padding=PAD_MODE)
                inp = {k: v.to(m.device) for k, v in inp.items()}
                with self.torch.no_grad():
                    try:
                        e = m.get_audio_features(**inp)
                    except RuntimeError:
                        m.to("cpu")
                        inp = {k: v.to("cpu") for k, v in inp.items()}
                        e = m.get_audio_features(**inp)
                if not isinstance(e, self.torch.Tensor):
                    e = getattr(e, "pooler_output", None) if hasattr(e, "pooler_output") else e[0]
                e = e.float().cpu().numpy()
                e /= np.linalg.norm(e, axis=1, keepdims=True) + 1e-9
                vecs.append(e)
            out[name] = np.concatenate(vecs, axis=0)
        return out


def _unit(t, torch):
    if not isinstance(t, torch.Tensor):
        t = t.pooler_output if hasattr(t, "pooler_output") else t[0]
    e = t.float().cpu().numpy()
    return e / (np.linalg.norm(e, axis=1, keepdims=True) + 1e-9)


def trim_for_embed(y, sr=CLAP_SR, long_cap=3.0, long_limit=8.0):
    """Start at the onset (minus 20 ms). A file longer than long_limit keeps only long_cap s."""
    on, end = onset_and_end(y, sr, floor_db=-45.0)
    a = max(0, int((on - 0.02) * sr))
    seg = y[a:]
    if len(seg) / sr > long_limit:
        seg = seg[: int(long_cap * sr)]
    else:
        seg = seg[: max(int((end - on + 0.05) * sr), 2400)]
    return seg


def list_library(roots):
    files = []
    for r in roots:
        for p in sorted(Path(r).rglob("*")):
            if p.is_file() and p.suffix.lower() in AUDIO_EXT and not p.name.startswith("."):
                files.append(p)
    return files
