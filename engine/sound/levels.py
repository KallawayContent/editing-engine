"""levels.py -- THE LEVEL OF A PLACED SOUND = HOW LOUD IT SOUNDS, not its loudest sample.

Why: a hook once set each sound's PEAK SAMPLE to the inspiration video's peak vs the voice. The inspiration video's swoosh was one sharp
spike over a quiet hiss (peak +14.9 dB, but loud only -3.6 dB vs the voice); our metal hit was loud from start to end, so at the same peak
it played 10 dB louder than the reference sound, and it sounded harsh and high-pitched. The pops were +2.6 and +4.9 dB too loud for the
same reason.

THE MEASURE (used by the mixer AND by the checks, so they agree):
  voice level  = the median of 0.4 s RMS blocks within 30 dB of the loudest block (the event_sounds.py / mix.py convention)
  sound level  = LOUD50 = the loudest 50 ms RMS window (5 ms hop) of the sound
  a sound's level vs the voice = LOUD50(sound) - voice level
The mixer scales each take so that LOUD50(take) - our voice level = LOUD50(reference sound) - the inspiration video's voice level.
The timing rule does not change: the take's peak (or attack) still goes on the inspiration video's frame.

Use:
  from levels import voice_level, loud50, ref_level, scale_to
  rel = ref_level(effects_stem, vocals_stem, t0, t1)        # the reference sound's level vs its voice (dB)
  take = scale_to(take, rel, our_voice_level)                 # our take at the same level vs our voice
  take, got = level_and_limit(take, rel, our_voice_level)    # the same, with the take's own peak limited (USE THIS: see the function)
  take, got = level_and_limit(take, sfx_rel(take, rel), our_voice_level)   # = the default: rel capped by the ceiling (SFX_LOUD10_DB)
CLI:
  ee levels ref STEMS_DIR T0 T1                               # print the reference sound's LOUD50 and PEAK vs the voice
  ee levels take TAKE.wav OUR_VOICE.wav                       # print a placed take's LOUD50 and PEAK vs our voice
  ee levels bed STEMS_DIR T0 T1                               # print the music bed's level vs the voice (mix.py bed_db)
Runs with the Editing Engine Python (numpy; ffmpeg on the PATH).
"""
import os, subprocess, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import paths  # noqa: E402,F401  (ffmpeg on the PATH)

SR = 48000
TOL_DB = 2.0     # a placed sound more than 2 dB from the reference level (LOUD50 vs the voice) = a FAIL
# THE CEILING: sounds placed at the inspiration video's LOUD50 (-1.5 dB vs the voice) sounded too loud: their loudest 10 ms were only 0.4 dB
# under the voice. In review rounds the sounds that sat right had their loudest 10 ms 5-9 dB under the voice.
# So every placed sound: the inspiration video's level OR quieter, and its loudest 10 ms never above SFX_LOUD10_DB vs the voice (the middle of that range).
SFX_LOUD10_DB = -7.0


def loud10(x, sr=SR):
    """The loudest 10 ms RMS window (2 ms hop) of a sound, in dBFS."""
    n, hop = int(0.01 * sr), int(0.002 * sr)
    if len(x) <= n:
        return float(20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9))
    c = np.cumsum(np.r_[0.0, x ** 2]); e = (c[n::hop] - c[:-n:hop][: len(c[n::hop])]) / n
    return float(10 * np.log10(e.max() + 1e-18))


def sfx_rel(take, ref_rel_db):
    """THE LEVEL TO USE for a placed take, as LOUD50 vs the voice: the inspiration video's level (ref_rel_db), lowered until the take's loudest
    10 ms sits at SFX_LOUD10_DB under the voice (the ceiling). Use: y, got = level_and_limit(take, sfx_rel(take, ref), our_voice)."""
    return min(ref_rel_db, SFX_LOUD10_DB - (loud10(take) - loud50(take)))


def pcm(p, a=0.0, d=None, sr=SR):
    cmd = ["ffmpeg", "-v", "error", "-ss", str(a), "-i", p] + (["-t", str(d)] if d else []) + ["-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32).astype(np.float64)


def voice_level(x, sr=SR):
    n = int(0.4 * sr); m = len(x) // n * n
    b = 20 * np.log10(np.sqrt((x[:m].reshape(-1, n) ** 2).mean(1)) + 1e-9)
    return float(np.median(b[b > b.max() - 30]))


def loud50(x, sr=SR):
    n, hop = int(0.05 * sr), int(0.005 * sr)
    if len(x) <= n:
        return float(20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9))
    c = np.cumsum(np.r_[0.0, x ** 2]); e = (c[n::hop] - c[:-n:hop][: len(c[n::hop])]) / n
    return float(10 * np.log10(e.max() + 1e-18))


def peak(x):
    return float(20 * np.log10(np.abs(x).max() + 1e-9))


def ref_level(effects, vocals, t0, t1, sr=SR):
    """the reference sound's LOUD50 vs the inspiration video's voice level (dB); effects / vocals = arrays or file paths."""
    fx = pcm(effects) if isinstance(effects, str) else effects
    vo = pcm(vocals) if isinstance(vocals, str) else vocals
    return loud50(fx[int(t0 * sr):int(t1 * sr)], sr) - voice_level(vo, sr)


def scale_to(take, rel_db, our_voice_db, sr=SR):
    """scale the take so that LOUD50(take) - our voice level = rel_db."""
    return take * 10 ** ((our_voice_db + rel_db - loud50(take, sr)) / 20)


def limit(x, ceiling_db=-4.0, attack_ms=1.0, release_ms=40.0, sr=SR):
    """a look-ahead peak limiter on ONE take (numpy only): the gain falls to ceiling/|x| over attack_ms before each peak and recovers over
    release_ms (exponential). No sample of the result is over ceiling_db."""
    c = 10 ** (ceiling_db / 20); need = np.minimum(1.0, c / (np.abs(x) + 1e-12))
    la = max(1, int(attack_ms * sr / 1000)); pad = np.r_[need, np.ones(la)]
    g = np.lib.stride_tricks.sliding_window_view(pad, la + 1).min(1)[: len(x)]          # the look-ahead: the lowest gain of the next la samples
    r = np.exp(-1.0 / (release_ms * sr / 1000)); out = np.empty_like(g); cur = 1.0
    for i, v in enumerate(g):                                                            # instant fall, smooth rise
        cur = v if v < cur else v + (cur - v) * r; out[i] = cur
    return x * out


def level_and_limit(take, rel_db, our_voice_db, ceiling_db=-4.0, sr=SR, iters=24):
    """THE TAKE AS IT WILL BE HEARD AFTER THE MASTER: an inspiration video's sounds were measured in a
    limited master, so their LOUD50 sits only ~6-10 dB under their peak; our raw click files have a sharper peak (15-20 dB over LOUD50).
    Scaled to the reference LOUD50 alone, our clicks peaked at +4.2 dBFS and the final limiter pulled them 3-9 dB under the level.
    So: limit the take by itself to ceiling_db, measure LOUD50, raise the gain, repeat until LOUD50 is on the level (+-0.2 dB).
    Returns (take, achieved LOUD50 vs the voice). The final mix limiter then has (almost) nothing left to cut."""
    tgt = our_voice_db + rel_db; g = 10 ** ((tgt - loud50(take, sr)) / 20); y = take * g
    for _ in range(iters):
        y = limit(take * g, ceiling_db, sr=sr); d = tgt - loud50(y, sr)
        if abs(d) <= 0.2: break
        g *= 10 ** (d / 20)
    return y, loud50(y, sr) - our_voice_db


def bed(x, sr=SR):
    """THE LEVEL OF A MUSIC BED: the median of 400 ms RMS windows (the same windows as voice_level). LOUD50 is for short sounds: on a bed
    it reads ~3 dB too loud (one measured bed: LOUD50 +3.2 dB, the bed really -13.2 dB under the voice)."""
    k = int(0.4 * sr); m = len(x) // k * k
    if m == 0:
        return float(20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9))
    return float(np.median(20 * np.log10(np.sqrt((x[:m].reshape(-1, k) ** 2).mean(1)) + 1e-9)))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "bed":
        S, t0, t1 = a[1], float(a[2]), float(a[3]); mu, vo = pcm(S + "/music.wav"), pcm(S + "/vocals.wav")
        print(f"music bed {bed(mu[int(t0 * SR):int(t1 * SR)]) - voice_level(vo):+.1f} dB vs the voice (use it as bed_db in mix.py)")
        sys.exit(0)
    if a and a[0] == "ref":
        S, t0, t1 = a[1], float(a[2]), float(a[3]); fx, vo = pcm(S + "/effects.wav"), pcm(S + "/vocals.wav"); vl = voice_level(vo)
        seg = fx[int(t0 * SR):int(t1 * SR)]
        print(f"LOUD50 {loud50(seg) - vl:+.1f} dB vs the voice | peak {peak(seg) - vl:+.1f} dB vs the voice")
    elif a and a[0] == "take":
        t, vl = pcm(a[1]), voice_level(pcm(a[2]))
        print(f"LOUD50 {loud50(t) - vl:+.1f} dB vs the voice | peak {peak(t) - vl:+.1f} dB vs the voice")
    else:
        print(__doc__)
