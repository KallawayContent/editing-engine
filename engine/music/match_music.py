"""match_music.py MUSIC_STEM T0 T1 SONGS_DIR OUT.json [--top 10]
WHICH SONG OF THE USER'S MUSIC FOLDER SOUNDS CLOSEST TO THE INSPIRATION VIDEO'S MUSIC?
MUSIC_STEM = the inspiration video's music alone (ref/rea/rN/stems/music.wav from `ee analyze`); T0-T1 = a stretch where the music plays
under the voice. The stem is cut into 10 s windows; each song gives 3 windows of 10 s (at 15 %, 40 % and 65 % of its length).
Score = the mean cosine similarity of the window means, with two CLAP models (laion/larger_clap_general + laion/clap-htsat-unfused,
Apache-2.0). Out: OUT.json = every song, best first, with its score and the window of the song that matches best (start_s: the place
to start the song in the video). A quiet bed is easy to miss: listen to the stem first (`ee levels bed ...` gives its level).
SONGS_DIR: the user's music folder (config.json "music_dir" when the argument is "-").
"""
import argparse
import glob
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); import paths  # noqa: E402
sys.path.insert(0, HERE)
from clap_common import Clap, probe_duration  # noqa: E402

SR = 48000
EXT = (".mp3", ".wav", ".m4a", ".aif", ".aiff", ".flac", ".ogg")


def load(p, t0, d):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t0), "-t", str(d), "-i", p, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                       capture_output=True)
    return np.frombuffer(r.stdout, np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stem"); ap.add_argument("t0", type=float); ap.add_argument("t1", type=float); ap.add_argument("songs"); ap.add_argument("out")
    ap.add_argument("--top", type=int, default=10)
    a = ap.parse_args()
    songs_dir = paths.setting("music_dir") if a.songs == "-" else a.songs
    if not songs_dir or not os.path.isdir(songs_dir):
        sys.exit("no music folder: give SONGS_DIR, or set music_dir in .local/config.json")
    songs = sorted(p for p in glob.glob(os.path.join(songs_dir, "**", "*"), recursive=True) if p.lower().endswith(EXT))
    if not songs:
        sys.exit(f"no songs in {songs_dir}")
    starts = list(np.arange(a.t0, max(a.t0 + 0.1, a.t1 - 9.9), 10.0)) or [a.t0]
    ref = [load(a.stem, s, min(10.0, a.t1 - s)) for s in starts]
    clap = Clap()
    R = clap.embed(ref)
    ref_mean = {k: (v.mean(0) / (np.linalg.norm(v.mean(0)) + 1e-9)) for k, v in R.items()}
    rows = []
    for p in songs:
        dur = probe_duration(p) or 0
        if dur < 12:
            continue
        ws = [max(0.0, f * dur - 5) for f in (0.15, 0.40, 0.65)]
        X = clap.embed([load(p, w, 10.0) for w in ws])
        score, best_w = 0.0, None
        per = []
        for k, v in X.items():
            m = v.mean(0); m /= np.linalg.norm(m) + 1e-9
            score += float(m @ ref_mean[k]) / len(X)
            per.append(v @ ref_mean[k])
        win = np.mean(per, axis=0)
        best_w = float(ws[int(np.argmax(win))])
        rows.append(dict(song=p, score=round(score, 4), start_s=round(best_w, 1), duration_s=round(dur, 1)))
        print(f"{score:.3f}  {os.path.basename(p)}", flush=True)
    rows.sort(key=lambda r: -r["score"])
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(dict(stem=a.stem, window=[a.t0, a.t1], songs_dir=songs_dir, ranking=rows), f, indent=1)
    print("\nbest:")
    for r in rows[:a.top]:
        print(f"  {r['score']:.3f}  {os.path.basename(r['song'])}  (from {r['start_s']} s)")


if __name__ == "__main__":
    main()
