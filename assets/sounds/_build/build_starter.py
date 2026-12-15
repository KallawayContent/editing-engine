"""build_starter.py KENNEY_DIR -- builds assets/sounds/ (the STARTER PACK of Editing Engine; all public domain, CC0).
Two sources:
  1. Kenney.nl packs (CC0): Interface Sounds, UI Audio, Digital Audio, Impact Sounds. The files CLAP ranked best for each job are copied
     (as 48 kHz WAV). KENNEY_DIR = a folder that holds the unpacked packs.
  2. Sounds made here from numbers (no recording; CC0 like the rest): whooshes (noise through a moving band), risers (a rising tone +
     noise that peaks at the END: the peak goes on the word), camera shutters (two clicks 70 ms apart), typing and counters (Kenney clicks
     in a fast, uneven row), flickers (a buzz that goes off and on three times).
The starter pack is basic. For a pro result, point Editing Engine at your own sound library (`ee sortsounds YOUR_FOLDER`)."""
import glob, json, os, subprocess, sys
import numpy as np
from scipy import signal

SR = 48000
K = sys.argv[1]
OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rng = np.random.default_rng(7)


def load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.float32).astype(np.float64)


def save(x, rel):
    p = os.path.join(OUT, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    x = x / (np.abs(x).max() + 1e-9) * 0.7
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f64le", "-ar", str(SR), "-ac", "1", "-i", "-", "-c:a", "pcm_s16le", p],
                   input=x.astype(np.float64).tobytes(), check=True)
    return rel


def find(name):
    hits = glob.glob(os.path.join(K, "**", name), recursive=True)
    if not hits:
        raise SystemExit("missing " + name)
    return load(hits[0])


def band_noise(dur, centers, width=0.35, env=None):
    """noise whose band centre (Hz) follows `centers` (sampled over the duration); width = the band width as a share of the centre."""
    n = int(dur * SR); x = rng.standard_normal(n)
    f, t, Z = signal.stft(x, SR, nperseg=1024)
    c = np.interp(t, np.linspace(0, t[-1], len(centers)), centers)
    M = np.exp(-0.5 * ((np.log(f[:, None] + 1) - np.log(c[None, :])) / width) ** 2)
    _, y = signal.istft(Z * M, SR, nperseg=1024); y = y[:n]
    if env is not None:
        y *= np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(env)), env)
    return y


def fade(x, a=0.004, b=0.02):
    na, nb = int(a * SR), int(b * SR); x = x.copy(); x[:na] *= np.linspace(0, 1, na); x[-nb:] *= np.linspace(1, 0, nb); return x


jobs = {}
def add(job, rel): jobs.setdefault(job, []).append(rel)

# 1. Kenney files by job (CLAP ranking + a listen-free sanity rule: short and clean)
pick = {"abrupt_change": ["switch2.wav", "switch4.wav", "switch26.wav"], "select": ["confirmation_003.wav", "toggle_002.wav", "click_002.wav"],
        "tick": ["toggle_002.wav", "tick_002.wav", "select_002.wav"], "glitch": ["error_008.wav", "error_007.wav", "error_004.wav"],
        "impact": ["impact_soft_heavy_003.ogg", "impact_soft_medium_004.ogg", "impact_soft_heavy_000.ogg"]}
for job, names in pick.items():
    for nm in names:
        add(job, save(fade(find(nm), 0.001, 0.01), f"{job}/kenney_{os.path.splitext(nm)[0]}.wav"))

# 2a. whooshes: a band that sweeps up then down, the loudest point at 55 %
for i, (dur, lo, hi) in enumerate([(0.38, 500, 2600), (0.5, 350, 1800), (0.3, 800, 3500)], 1):
    env = np.concatenate([np.linspace(0, 1, 55) ** 2, np.linspace(1, 0, 45) ** 1.5])
    add("whoosh", save(fade(band_noise(dur, [lo, hi, lo * 0.8], 0.45, env)), f"whoosh/made_whoosh_{i}.wav"))

# 2b. risers: a rising tone + rising noise, the peak on the LAST 40 ms (the word), then a 60 ms fall
def riser(dur, f0, f1, noise=0.6):
    n = int(dur * SR); t = np.arange(n) / SR
    f = f0 * (f1 / f0) ** (t / dur); ph = 2 * np.pi * np.cumsum(f) / SR
    tone = np.sin(ph) + 0.35 * np.sin(2 * ph) + 0.15 * np.sin(3 * ph)
    nz = band_noise(dur, [f0 * 2, f1 * 3], 0.5)
    nz /= np.abs(nz).max() + 1e-9
    x = (tone * 0.5 + noise * nz) * (t / dur) ** 2.2
    tail = int(0.06 * SR); x = np.concatenate([x, x[-1] * np.linspace(1, 0, tail) * np.sin(ph[-1] + 2 * np.pi * f1 * np.arange(tail) / SR)])
    return fade(x, 0.01, 0.01)
add("riser_short", save(riser(1.2, 180, 900), "riser_short/made_riser_short_1.wav"))
add("riser_short", save(riser(1.6, 140, 700, 0.8), "riser_short/made_riser_short_2.wav"))
add("riser_long", save(riser(4.0, 90, 700, 0.7), "riser_long/made_riser_long_1.wav"))
hit = find("impact_soft_heavy_003.ogg")
r = riser(1.8, 120, 800, 0.7); y = np.concatenate([r, np.zeros(len(hit))]); y[len(r) - int(0.03 * SR):len(r) - int(0.03 * SR) + len(hit)] += hit * 0.9
add("riser_hit", save(fade(y, 0.01, 0.05), "riser_hit/made_riser_hit_1.wav"))

# 2c. camera shutters: a sharp click, then a softer one 70 ms later (the mirror and the curtain), a little noise between
def shutter(c1, c2, gap=0.07, body=0.2):
    a, b = find(c1), find(c2) * 0.7
    n = int(gap * SR) + len(b); x = np.zeros(max(len(a), n)); x[:len(a)] += a; x[int(gap * SR):int(gap * SR) + len(b)] += b
    nz = band_noise(gap, [3000, 2000], 0.6, [0, 1, 0]); x[:len(nz)] += nz / (np.abs(nz).max() + 1e-9) * body * np.abs(a).max()
    sos = signal.butter(2, 700, "highpass", fs=SR, output="sos"); return fade(signal.sosfilt(sos, x), 0.001, 0.02)
add("text_appears", save(shutter("switch2.wav", "switch4.wav"), "text_appears/made_shutter_soft.wav"))
add("text_appears", save(shutter("switch26.wav", "switch27.wav", 0.06, 0.1), "text_appears/made_shutter_quick.wav"))
add("big_appears", save(shutter("switch33.wav", "switch_004.wav", 0.09, 0.3), "big_appears/made_shutter_big.wav"))
add("big_appears", save(shutter("switch_005.wav", "switch6.wav", 0.08, 0.35), "big_appears/made_shutter_deep.wav"))

# 2d. typing + counters: short clicks in a fast uneven row
def row(names, dur, rate, jitter=0.35, gains=(-4, 0)):
    clicks = [find(n) for n in names]; n = int(dur * SR); x = np.zeros(n + SR); t = 0.0
    while t < dur:
        c = clicks[rng.integers(len(clicks))] * 10 ** (rng.uniform(*gains) / 20); i = int(t * SR); x[i:i + len(c)] += c
        t += (1 / rate) * (1 + rng.uniform(-jitter, jitter))
    return fade(x[:n], 0.002, 0.05)
keys = ["click_001.wav", "click_003.wav", "click_004.wav", "click1.wav", "click2.wav", "click3.wav"]
add("typing", save(row(keys, 3.0, 13), "typing/made_typing_1.wav"))
add("typing", save(row(keys[::-1], 3.0, 10, 0.5), "typing/made_typing_2.wav"))
add("count_up", save(row(["tick_001.wav", "tick_002.wav"], 2.5, 18, 0.1, (-3, 0)), "count_up/made_counter_ticks.wav"))
add("count_up", save(row(["switch26.wav", "switch27.wav"], 2.5, 14, 0.15, (-3, 0)), "count_up/made_counter_flip.wav"))

# 2e. flickers: a buzz that goes off and on three times (the sound flickers like the text)
def flicker(dur=0.6):
    n = int(dur * SR); t = np.arange(n) / SR
    buzz = np.sign(np.sin(2 * np.pi * 120 * t)) * 0.3 + band_noise(dur, [4000, 4000], 0.4) * 3
    gate = np.ones(n)
    for a, b in ((0.08, 0.16), (0.24, 0.3), (0.38, 0.47)):
        gate[int(a * SR):int(b * SR)] = 0.05
    gate = np.convolve(gate, np.ones(96) / 96, "same")
    x = buzz * gate; c = find("switch36.wav") * 2
    for s in (0.0, 0.16, 0.3, 0.47):
        i = int(s * SR); x[i:i + len(c)] += c[:max(0, min(len(c), n - i))]
    return fade(x, 0.002, 0.03)
add("flicker", save(flicker(), "flicker/made_flicker_1.wav"))

# 2f. the flash cut: a bright whoosh into a shutter
w = band_noise(0.45, [900, 5000], 0.5, np.concatenate([np.linspace(0, 1, 70) ** 2, np.linspace(1, 0.2, 30)]))
s = shutter("switch33.wav", "switch_004.wav", 0.09, 0.3); y = np.zeros(len(w) + len(s)); y[:len(w)] += w / (np.abs(w).max() + 1e-9) * 0.6
y[len(w) - int(0.05 * SR):len(w) - int(0.05 * SR) + len(s)] += s / (np.abs(s).max() + 1e-9)
add("flash_cut", save(fade(y, 0.01, 0.03), "flash_cut/made_flash_1.wav"))

with open(os.path.join(OUT, "starter_jobs.json"), "w") as f:
    json.dump(jobs, f, indent=1)
print({k: len(v) for k, v in jobs.items()})
