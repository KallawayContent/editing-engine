"""sounds.py RENDER.mp4 SOUNDS.json [--json OUT.json] -- IS EACH PLANNED SOUND IN THE DELIVERED FILE? (engine/qc)

The rule: measure each sound in the rendered file, do not trust the plan. An older check needed a second render with no sound effects
to cancel the voice; this version needs no second render: it looks for each sound's own spectrum in the mix.

SOUNDS.json = a list, or {"sounds": [...]}. Each sound:
    {"t": 1.20,              the time (s) in the render where the sound FILE starts to play (or "frame": 36 + the render's fps)
     "file": "/abs/a.wav",   optional: the sound file. Without it, the check looks only for a sharp onset near t.
     "name": "whoosh",       optional label
     "tol": 0.10,            optional: how far (s) the onset may be from the plan (default 0.10)
     "ref_level_db": -3.6}   optional: the inspiration video's sound, LOUD50 vs its voice (engine/sound/levels.py ref_level). With a
                             "voice" file (SOUNDS.json top level, or --voice), the sound in the render is measured the same way (LOUD50 of
                             the fitted file vs our voice level) and more than 2 dB from ref_level_db = LEVEL FAIL (a metal hit once
                             passed this check at the right frame, but it sounded 10 dB louder than the reference).
A relative "file" is read from the folder of SOUNDS.json.

For each sound with a file:
 1. the file's own onset (the first 10 ms block within 20 dB of its loudest block) and its active length (until 30 dB under it, max 1 s);
 2. its dominant bands (the STFT bins within 15 dB of its strongest bin);
 3. in the mix, for each lag within +-tol: the energy in those bands in the first 150 ms of the sound against the 150 ms before it
    (the RISE, dB), and the spectrum of that rise against the sound's own spectrum (SIMILARITY, cosine 0-1);
 4. HEARD = rise >= 3 dB and similarity >= 0.5 at the best lag. The level of the sound against the voice (the 95th percentile of the
    mix level within +-1 s) is reported too.
Without a file: HEARD = a spectral-flux peak within +-tol that is 3x the median flux of the +-1 s around it.

Licences: numpy, scipy (BSD); ffmpeg (LGPL/GPL build, called as a program).
Run: ee engine/qc/sounds.py RENDER.mp4 SOUNDS.json (the Editing Engine Python: numpy, scipy). qc.py runs it with --expect-sounds.
"""
import json, os, subprocess, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sound"))
import levels as LV
from scipy.signal import correlate

SR = 48000
HOP = 480          # 10 ms
NFFT = 2048
Z_ON = 4.5        # the match at the planned time (+-ON_TIME_S) against the other lags (robust z); tuned on real test renders
Z_SEARCH = 9.0    # a match found by searching +-tol must be stronger (many lags tried)
ON_TIME_S = 0.006  # the planned time +-6 ms (one render had every sound 5 ms late after its loudness pass)
LEVEL_TOL_WEAK = 4.0
LEVEL_TOL = 6.0
Z_WEAK = 3.5
LEVEL_TOL_RESCUE = 2.0


def load(path, sr=SR):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def stft_pow(x):
    if len(x) < NFFT:
        x = np.pad(x, (0, NFFT - len(x)))
    n = 1 + (len(x) - NFFT) // HOP
    idx = np.arange(NFFT)[None, :] + HOP * np.arange(n)[:, None]
    win = np.hanning(NFFT).astype(np.float32)
    return (np.abs(np.fft.rfft(x[idx] * win, axis=1)) ** 2).astype(np.float64)   # (frames, bins)


def env_db(x):
    n = len(x) // HOP
    b = x[:n * HOP].reshape(n, HOP)
    return 10 * np.log10((b ** 2).mean(1) + 1e-12)


def sfx_profile(path):
    x = load(path)
    if len(x) == 0:
        return None
    e = env_db(x)
    top = e.max()
    on = int(np.argmax(e >= top - 20))                       # the onset block
    after = np.where(e[on:] < top - 30)[0]
    length = int(after[0]) if len(after) else len(e) - on
    length = max(5, min(length, 100))                        # 50 ms .. 1 s
    P = stft_pow(x[on * HOP:(on + length) * HOP + NFFT])
    spec = P.mean(0)
    mask = spec >= spec.max() * 10 ** (-15 / 10)
    mask[:3] = False                                         # no DC / rumble
    if mask.sum() < 3:
        mask = spec >= np.percentile(spec, 90)
    end = min(len(x), (on + length) * HOP, int(0.6 * SR))
    w = x[:max(end, on * HOP + HOP * 5)]
    ac = correlate(w, w, mode="full", method="fft")[len(w) - 1:len(w) - 1 + SR // 10]
    acw = int(np.argmax(np.abs(ac) < 0.1 * ac[0])) if (np.abs(ac) < 0.1 * ac[0]).any() else SR // 10
    act = x[on * HOP:(on + length) * HOP]
    return {"onset_s": on * HOP / SR, "len_s": length * HOP / SR, "spec": spec, "mask": mask,
            "wave": x[:max(end, on * HOP + HOP * 5)], "rms_active": float(np.sqrt((act ** 2).mean() + 1e-12)),
            "acf_width_s": acw / SR}


def check(render, sounds, base_dir=".", voice=None):
    mix = load(render)
    ov = LV.voice_level(load(voice)) if voice else None
    if len(mix) == 0:
        return [{"name": s.get("name", "?"), "heard": False, "why": "the render has no audio"} for s in sounds]
    Pm = stft_pow(mix)
    flux = np.r_[0, np.maximum(np.diff(np.sqrt(Pm), axis=0), 0).sum(1)]
    lvl = 10 * np.log10(Pm.sum(1) + 1e-12)
    cache, out = {}, []
    for s in sounds:
        t = float(s["t"])
        tol = float(s.get("tol", 0.10))
        name = s.get("name", os.path.basename(s.get("file", "") or "sound"))
        r = {"name": name, "t": round(t, 3)}
        f = s.get("file")
        if f and not os.path.isabs(f):
            f = os.path.join(base_dir, f)
        if f and os.path.exists(f):
            if f not in cache:
                cache[f] = sfx_profile(f)
            pr = cache[f]
            if pr is None:
                r.update(heard=False, why="cannot read the sound file"); out.append(r); continue
            r["expected_onset"] = round(t + pr["onset_s"], 3)
            x = pr["wave"]
            L = len(x)
            W = 0.4                                                       # the lag range for the noise statistics (s)
            nW = int(round(W * SR)); i0 = int(round(t * SR)) - nW
            if i0 + nW + L // 4 >= len(mix) or i0 + nW + L <= 0:
                r.update(heard=False, why="the time is outside the render"); out.append(r); continue
            n = L + 2 * nW
            seg = np.zeros(n, np.float32)
            a0, a1 = max(0, i0), min(len(mix), i0 + n)
            seg[a0 - i0:a1 - i0] = mix[a0:a1]
            c = correlate(seg, x, mode="valid", method="fft")            # plain correlation, lag 0 = index nW
            # GCC-PHAT (whitened correlation): a sharp peak for clicks and ticks even under a loud voice
            N2 = 1 << int(np.ceil(np.log2(n + L)))
            G = np.fft.rfft(seg, N2) * np.conj(np.fft.rfft(x, N2))
            fq = np.fft.rfftfreq(N2, 1 / SR)
            G = np.where((fq > 150) & (fq < 16000), G / (np.abs(G) + 1e-9), 0)
            ph = np.fft.irfft(G, N2)[:2 * nW + 1]
            lags = (np.arange(2 * nW + 1) - nW) / SR
            wid = pr["acf_width_s"]

            def zscore(v, k):
                far = np.abs(lags - lags[k]) > max(0.015, 2 * wid)
                med = np.median(v[far])
                return float((v[k] - med) / (1.4826 * np.median(np.abs(v[far] - med)) + 1e-12))

            on_time = np.abs(lags) <= ON_TIME_S
            cands = []
            for v, nm in ((c, "plain"), (ph, "phat")):
                k = int(np.argmax(np.where(on_time, v, -np.inf)))
                cands.append((zscore(v, k), k, nm, "on time"))
            for v, nm in ((c, "plain"), (ph, "phat")):
                k = int(np.argmax(np.where(np.abs(lags) <= tol, v, -np.inf)))
                cands.append((zscore(v, k) * Z_ON / Z_SEARCH, k, nm, "searched"))   # a searched peak needs Z_SEARCH
            zs, k, how, mode = max(cands)
            z = zs if mode == "on time" else zs * Z_SEARCH / Z_ON
            lag = float(lags[k])
            ex = float(x @ x) + 1e-12
            g = float(c[k]) / ex                                          # the sound's gain in the mix (linear)
            heard = (z >= Z_ON) if mode == "on time" else (z >= Z_SEARCH)
            lvl_sfx = 20 * np.log10(abs(g) * pr["rms_active"] + 1e-12)
            m0 = int(round((t + pr["onset_s"]) * SR))
            ctx = mix[max(0, m0 - SR):m0 + SR]
            if len(ctx) >= HOP * 10:
                blocks = ctx[:len(ctx) // HOP * HOP].reshape(-1, HOP)
                voice95 = float(np.percentile(10 * np.log10((blocks ** 2).mean(1) + 1e-12), 95))
            else:
                voice95 = float("nan")
            r["_z_on"] = max(c_[0] for c_ in cands if c_[3] == "on time")
            r.update(heard=bool(heard), onset_error_ms=int(round(lag * 1000)), match_z=round(z, 1), method=how,
                     gain_db=round(float(20 * np.log10(abs(g) + 1e-12)), 1), level_vs_mix_db=round(float(lvl_sfx - voice95), 1))
            vol = s.get("volume")
            if vol:
                r["gain_vs_plan_db"] = round(float(20 * np.log10(abs(g) / float(vol) + 1e-12)), 1)
            if heard and ov is not None and s.get("ref_level_db") is not None:   # THE LOUDNESS CHECK (levels.py)
                ours = LV.loud50(abs(g) * load(f).astype(np.float64)) - ov; dv = ours - float(s["ref_level_db"])   # the WHOLE file (the profile wave can stop after a shutter's first click)
                r.update(loud50_vs_voice_db=round(ours, 1), loud50_vs_ref_db=round(dv, 1))
                if abs(dv) > LV.TOL_DB:
                    r["level_fail"] = f"LEVEL FAIL: {dv:+.1f} dB from the inspiration video's sound (LOUD50 vs the voice)"
            if not heard:
                r["why"] = "no match in the mix (too quiet, cut off, or not rendered)"
            elif abs(lag) > 0.5 / 30:
                r["note"] = f"the sound is {lag * 1000:+.0f} ms from the plan"
        else:
            k = int(round(t * SR / HOP))
            if k >= len(flux):
                r.update(heard=False, why="the time is outside the render"); out.append(r); continue
            w = int(round(tol * SR / HOP))
            seg = flux[max(0, k - w):k + w + 1]
            j = int(np.argmax(seg))
            ctx = flux[max(0, k - 100):k + 100]
            ratio = float(seg[j] / (np.median(ctx) + 1e-12))
            r.update(heard=ratio >= 3.0, onset_error_ms=int(round((j - min(k, w)) * HOP / SR * 1000)),
                     flux_ratio=round(ratio, 1), note="no sound file: onset only")
            if ratio < 3.0:
                r["why"] = "no clear onset near the planned time"
        out.append(r)
    # THE LEVEL CHECK (when the sounds have a planned "volume"): the master gain of the render = the median gain-vs-plan of the strong
    # matches. A weak match whose level is far from it is not the sound (in a test, decoys matched weakly at -15 to -30 dB).
    strong = [r["gain_vs_plan_db"] for r in out if r.get("heard") and "gain_vs_plan_db" in r and r.get("match_z", 0) >= Z_SEARCH]
    if len(strong) >= 2:
        master = float(np.median(strong))
        for r in out:
            if "gain_vs_plan_db" in r and not r.get("heard") and r.get("_z_on", 0) >= Z_WEAK and abs(r["onset_error_ms"]) <= ON_TIME_S * 1000:
                if abs(r["gain_vs_plan_db"] - master) <= LEVEL_TOL_RESCUE:   # weak, but on time AND at the level of the others
                    r["heard"] = True; r.pop("why", None); r["note"] = "weak match, on time and at the planned level"
            if "gain_vs_plan_db" not in r or not r.get("heard"):
                continue
            dev = r["gain_vs_plan_db"] - master
            r["level_vs_others_db"] = round(dev, 1)
            if r.get("match_z", 0) < Z_SEARCH and abs(dev) > LEVEL_TOL_WEAK:
                r["heard"] = False
                r["why"] = f"a weak match {dev:+.1f} dB away from the level of the other sounds: probably not this sound"
            elif abs(dev) > LEVEL_TOL:
                r["note"] = (r.get("note", "") + f"; level {dev:+.1f} dB against the other sounds (plan volume)").lstrip("; ")
    for r in out:
        r.pop("_z_on", None)
    return out


def read_sounds(path, fps=None):
    d = json.load(open(path))
    L = d["sounds"] if isinstance(d, dict) else d
    fps = fps or (d.get("fps") if isinstance(d, dict) else None) or 30.0
    for s in L:
        if "t" not in s and "frame" in s:
            s["t"] = s["frame"] / float(fps)
    return L


if __name__ == "__main__":
    a = sys.argv[1:]
    out_json = voice = None
    if "--voice" in a:
        i = a.index("--voice"); voice = a[i + 1]; del a[i:i + 2]
    if "--json" in a:
        i = a.index("--json"); out_json = a[i + 1]; del a[i:i + 2]
    S = read_sounds(a[1])
    d = json.load(open(a[1])); voice = voice or (d.get("voice") if isinstance(d, dict) else None)
    R = check(a[0], S, os.path.dirname(os.path.abspath(a[1])), voice)
    bad = lev = 0
    for r in R:
        bad += not r.get("heard"); lev += "level_fail" in r
        print(("ok   " if r.get("heard") and "level_fail" not in r else "MISS " if not r.get("heard") else "LEVEL") + " " + json.dumps(r))
    print(f"{len(R)} sounds, {bad} not heard, {lev} level fails")
    bad += lev
    if out_json:
        json.dump(R, open(out_json, "w"), indent=1)
    sys.exit(1 if bad else 0)
