"""loudlib.py -- the shared loudness meter of engine/voice/ (ffmpeg's ebur128 filter = ITU-R BS.1770-4 / EBU R128).

One meter for everything (the references, the voice before the render, the final mix), so the numbers compare directly.
A NumPy BS.1770 meter (K-weighting, 0.4 s blocks, -70 LUFS absolute gate, -10 LU relative gate) agreed with ffmpeg within about
0.2 LU. Here ffmpeg does it, plus the true peak (4x oversampled) and the loudness range (LRA).
ffmpeg: an LGPL/GPL build from the PATH (setup installs it); it runs as a separate program, nothing is linked.
"""
import json, re, subprocess


def measure(path, start=None, dur=None):
    """-> {"I": integrated LUFS, "LRA": LU, "TP": true peak dBTP, "S_max": the loudest 3 s (short-term) LUFS, "dur": seconds}"""
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-nostats"]
    if start is not None: cmd += ["-ss", str(start)]
    if dur is not None: cmd += ["-t", str(dur)]
    cmd += ["-i", path, "-vn", "-af", "ebur128=peak=true:framelog=info", "-f", "null", "-"]
    e = subprocess.run(cmd, capture_output=True, text=True).stderr
    summ = e[e.rfind("Summary:"):]
    if "Summary:" not in e: raise SystemExit(f"no audio measured in {path}:\n{e[-800:]}")
    g = lambda pat: float(re.search(pat, summ).group(1))
    S = [float(v) for v in re.findall(r"\bS:\s*(-?[\d.]+)", e[:e.rfind("Summary:")]) if float(v) > -70]
    t = [float(v) for v in re.findall(r"\bt:\s*([\d.]+)", e[:e.rfind("Summary:")])]
    return dict(I=g(r"I:\s+(-?[\d.]+) LUFS"), LRA=g(r"LRA:\s+(-?[\d.]+) LU"), TP=g(r"Peak:\s+(-?[\d.inf]+) dBFS"),
                S_max=round(max(S), 1) if S else None, dur=round(t[-1], 2) if t else None)


def target_from(arg):
    """a number ("-14") or a refs JSON from measure_refs.py (its "target_lufs")"""
    try: return float(arg), "given"
    except ValueError:
        d = json.load(open(arg)); return float(d["target_lufs"]), f"references ({arg})"


def apply_gain(src, out, gain_db, tp_ceiling=-1.0, video_copy=True):
    """gain, then a limiter. The limiter works on samples, and the true peak (and the AAC encode) can land up to ~0.5 dB above
    its limit, so it is set 0.6 dB under the ceiling. Video (if any) is copied unchanged."""
    lim = 10 ** ((tp_ceiling - 0.6) / 20)
    af = f"volume={gain_db:.2f}dB,alimiter=limit={lim:.4f}:attack=5:release=50:level=disabled:asc=1"
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", src, "-af", af]
    if out.lower().endswith((".mp4", ".mov", ".m4v")):
        cmd += (["-c:v", "copy"] if video_copy else []) + ["-c:a", "aac", "-b:a", "256k", "-ar", "48000"]
    else:
        cmd += ["-c:a", "pcm_s24le", "-ar", "48000"]
    subprocess.run(cmd + [out], check=True)
