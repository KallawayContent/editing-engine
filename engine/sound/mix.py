"""mix.py MIX.json -- THE SOUND OF A FINISHED VIDEO: the voice + the sound effects + the music, at the right levels, two mixes (with and
without music). Every engine video uses it (docs/SOUND.md).

MIX.json (all paths absolute or relative to the folder of MIX.json; times on the video's frames):
{
  "fps": "24000/1001",                  the frame rate of the video (a fraction or a number)
  "voice": "edit/cut/voice.wav",        the cut voice track (frame 0 = the video's frame 0)
  "duration_f": 2076,                   optional: the length in frames (default: the voice's length)
  "reference": "ref/r1.mp4",            optional: the inspiration video; its loudness becomes the target (default -14 LUFS)
  "ref_level_db": -1.5,                 optional: the inspiration video's median sound level, LOUD50 vs its voice (levels.py ref ...).
                                        Each sound gets this level OR QUIETER: its loudest 10 ms never above levels.SFX_LOUD10_DB (-7 dB)
                                        under the voice (THE CEILING). Without ref_level_db the ceiling alone sets the level.
  "sounds": [ {"frame": 76, "file": "<a sound file>", "job": "a card cuts in", "event": "the term card comes in",
               "frames": null,          frames = how long the take plays (null = the whole take); a long take gets an 80 ms fade
               "start_s": 0.1, "end_s": 0.38} ],   optional: play only this part of the file (one take of a file with many takes;
                                        .local/sound_jobs.json gives them for the creator's sounds: copy them into the sound)
  "music": {"file": "<a song>", "start_s": 39.0, "bed_db": -13.2, "fade_s": 1.5},   optional. bed_db = the bed's level vs the voice
                                        (levels.py bed STEMS_DIR T0 T1 on the inspiration video; about -13 to -18 dB is usual)
  "out": "renders"                      the output folder
}
Out (in "out"): mix_music.wav, mix_nomusic.wav, fx.wav, voice_mix.wav, sounds.json (for engine/qc --expect-sounds), mix_log.json.
Each take starts at its first real sound (the file's silent lead-in is cut), so the sound lands ON its frame.
A take that loses more than 3 dB of its punch (crest) to reach its level is limited less (never squash a file: a file that needs it is
the wrong file). Loudness: the target +-0.2 LU, a soft limiter (peak 0.89).
"""
import json
import os
import re
import subprocess
import sys
from fractions import Fraction

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); import paths  # noqa: E402,F401
sys.path.insert(0, HERE)
from levels import SFX_LOUD10_DB, bed, level_and_limit, loud10, loud50, pcm, peak, sfx_rel, voice_level  # noqa: E402

SR = 48000


def onset(x, thr_db=-35):
    e = 20 * np.log10(np.abs(x) + 1e-9)
    hit = e > e.max() + thr_db + 15
    i = int(np.argmax(hit)) if hit.any() else 0
    return max(0, i - int(0.004 * SR))


def crest(x):
    return peak(x) - loud50(x)


def lufs(x):
    r = subprocess.run(["ffmpeg", "-v", "info", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af", "ebur128", "-f", "null", "-"],
                       input=x.astype(np.float32).tobytes(), capture_output=True)
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr.decode())[-1])


def write(x, path):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af", "alimiter=limit=0.89:level=false",
                    "-ac", "2", path], input=x.astype(np.float32).tobytes(), check=True)


def main(spec_path):
    base = os.path.dirname(os.path.abspath(spec_path))
    with open(spec_path, encoding="utf-8") as f:
        S = json.load(f)
    P = lambda p: p if os.path.isabs(p) else os.path.join(base, p)  # noqa: E731
    fps = float(Fraction(str(S["fps"])))
    voice = pcm(P(S["voice"]))
    n = int(round(S["duration_f"] / fps * SR)) if S.get("duration_f") else len(voice)
    v = np.pad(voice[:n], (0, max(0, n - len(voice))))
    vl = voice_level(v)
    ref_rel = S.get("ref_level_db")
    out_dir = P(S.get("out", "renders")); os.makedirs(out_dir, exist_ok=True)
    fx = np.zeros(n); log = []
    for e in S.get("sounds", []):
        s_in = float(e.get("start_s") or 0.0)
        x = pcm(P(e["file"]), s_in, (float(e["end_s"]) - s_in) if e.get("end_s") else None)
        if e.get("end_s"):
            fo = min(len(x), int(0.03 * SR)); x = x.copy(); x[len(x) - fo:] *= np.linspace(1, 0, fo)   # a 30 ms fade at the end of the part
        x = x[onset(x):]
        if e.get("frames"):
            L = int(round(e["frames"] / fps * SR)) + int(0.08 * SR); x = x[:L].copy(); fd = min(len(x), int(0.08 * SR))
            x[-fd:] *= np.linspace(1, 0, fd)
        c0 = crest(x)
        rel = sfx_rel(x, ref_rel if ref_rel is not None else 99.0)
        y, got = level_and_limit(x, rel, vl, ceiling_db=-4.0)
        lost = c0 - crest(y)
        if lost > 3.0:
            y, got = level_and_limit(x, rel, vl, ceiling_db=-1.0); lost = c0 - crest(y)
        s0 = int(round(e["frame"] / fps * SR))
        if s0 >= n:
            print(f"skipped (after the end): frame {e['frame']} {e.get('event', '')}"); continue
        m = min(len(y), n - s0); fx[s0:s0 + m] += y[:m]
        log.append(dict(frame=e["frame"], t=round(e["frame"] / fps, 3), file=e["file"], job=e.get("job", ""), event=e.get("event", ""),
                        length_s=round(len(y) / SR, 3), level_target_db=round(rel, 2), level_got_db=round(got, 2),
                        loud10_db=round(loud10(y) - vl, 2), crest_lost_db=round(lost, 2)))
        print(f"f{e['frame']:5d} {e['frame'] / fps:7.2f}s  LOUD50 {got:+.1f} dB, loudest 10 ms {loud10(y) - vl:+.1f} dB vs the voice  {e.get('event', '')}")
    mixes = [("nomusic", v + fx)]
    mu_log = None
    if S.get("music"):
        M = S["music"]
        mu = pcm(P(M["file"]), float(M.get("start_s", 0)), n / SR + 0.1)[:n]; mu = np.pad(mu, (0, max(0, n - len(mu))))
        bed_db = float(M.get("bed_db", -15.0))
        mu *= 10 ** ((vl + bed_db - bed(mu)) / 20)
        fo = int(float(M.get("fade_s", 1.5)) * SR); mu[-fo:] *= np.linspace(1, 0, fo)
        mixes.insert(0, ("music", v + fx + mu))
        mu_log = dict(file=M["file"], start_s=M.get("start_s", 0), bed_db=bed_db)
        print(f"music: {os.path.basename(M['file'])} from {M.get('start_s', 0)} s, bed {bed_db:+.1f} dB vs the voice")
    target = lufs(pcm(P(S["reference"]))) if S.get("reference") else -14.0
    res = {}
    for name, x in mixes:
        g = target - lufs(x)
        for _ in range(5):
            write(x * 10 ** (g / 20), os.path.join(out_dir, f"mix_{name}.wav")); got = lufs(pcm(os.path.join(out_dir, f"mix_{name}.wav"))[:n])
            if abs(got - target) <= 0.2:
                break
            g += target - got
        res[name] = dict(gain_db=round(g, 2), lufs=round(got, 2))
        if name == mixes[0][0]:
            write(fx * 10 ** (g / 20), os.path.join(out_dir, "fx.wav")); write(v * 10 ** (g / 20), os.path.join(out_dir, "voice_mix.wav"))
            with open(os.path.join(out_dir, "sounds.json"), "w", encoding="utf-8") as f:
                json.dump(dict(voice=os.path.join(out_dir, "voice_mix.wav"),
                               sounds=[dict(t=round(e["t"], 4), file=P(e["file"]), name=e["event"], ref_level_db=e["level_target_db"]) for e in log]),
                          f, indent=1)
        print(f"{name}: target {target:.1f} LUFS, got {got:.1f}")
    dur_s = n / SR
    with open(os.path.join(out_dir, "mix_log.json"), "w", encoding="utf-8") as f:
        json.dump(dict(voice_level_dbfs=round(vl, 2), sounds_per_10s=round(len(log) / (dur_s / 10), 2), ref_level_db=ref_rel,
                       ceiling_loud10_db=SFX_LOUD10_DB, music=mu_log, target_lufs=round(target, 2), mixes=res, sounds=log), f, indent=1)
    print("out:", out_dir)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: mix.py MIX.json")
    main(sys.argv[1])
