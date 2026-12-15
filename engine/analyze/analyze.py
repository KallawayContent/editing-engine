"""analyze.py PROJECT_DIR INSPIRATION_VIDEO [INSPIRATION_VIDEO ...] [--lang en] [--raw RAW_VIDEO [--script SCRIPT]]
STEP 1 OF EVERY EDITING ENGINE: break down each inspiration video, and (with --raw) cut the creator's raw video, all in one command.

For each inspiration video (named r1, r2 ... in the order given):
  PROJECT_DIR/ref/rN.mp4                   a copy of the inspiration video (the original is never changed)
  PROJECT_DIR/ref/rea/rN/                  rea-video's breakdown (Apache-2.0, github.com/JuneYaooo/rea-video): shots, text, VIDEO.md, and
                                           stems/vocals.wav, music.wav, effects.wav (the voice, the music and the sound effects apart)
  PROJECT_DIR/ref/words_rN/words.json      every spoken word with exact times (engine/cut/transcribe.py)
  PROJECT_DIR/ref/events_rN.json           every picture / card / full-frame cut-in with its frame (engine/qc/events.py)
  PROJECT_DIR/face/rN_faces.json           the face on every frame (engine/face/face_track.py)
  PROJECT_DIR/ref/NAMES.txt                which file is r1, r2 ...
With --raw: PROJECT_DIR/edit/ = the cut stage of the raw video (engine/cut/run.py: words, best takes, the cut, the checks).
The steps of one video run in parallel. Logs: PROJECT_DIR/logs/.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); import paths  # noqa: E402

PY = sys.executable
E = paths.ENGINE


def rea_cmd():
    """rea-video's command: the one installed next to this Python (setup installs it), else the one on the PATH."""
    d = os.path.dirname(sys.executable)
    for c in ("rea-video", "rea-video.exe"):
        p = os.path.join(d, c)
        if os.path.exists(p):
            return [p]
    p = shutil.which("rea-video")
    return [p] if p else [PY, "-m", "rea_video.cli"]


def run(cmd, log):
    os.makedirs(os.path.dirname(log), exist_ok=True)
    with open(log, "w", encoding="utf-8") as f:
        r = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT)
    return r.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project"); ap.add_argument("videos", nargs="+")
    ap.add_argument("--lang", default="en"); ap.add_argument("--raw"); ap.add_argument("--script")
    ap.add_argument("--skip-rea", action="store_true", help="no rea-video breakdown (faster; no stems = no sound / music measures)")
    a = ap.parse_args()
    P = os.path.abspath(a.project)
    for d in ("ref/rea", "face", "logs", "edit"):
        os.makedirs(os.path.join(P, d), exist_ok=True)
    names = []
    jobs = []
    for i, v in enumerate(a.videos, 1):
        r = f"r{i}"
        dst = os.path.join(P, "ref", f"{r}.mp4")
        if not os.path.exists(dst):
            if v.lower().endswith(".mp4"):
                shutil.copy2(v, dst)
            else:
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", v, "-c", "copy", dst], check=True)
        names.append(f"{r} = {os.path.basename(v)}")
        if not a.skip_rea:
            jobs.append((f"{r} breakdown (rea-video)", rea_cmd() + ["decompose", dst, "-o", os.path.join(P, "ref", "rea", r), "--lang", a.lang],
                         os.path.join(P, "logs", f"rea_{r}.log")))
        jobs.append((f"{r} words", [PY, os.path.join(E, "cut", "transcribe.py"), dst, os.path.join(P, "ref", f"words_{r}"), "--lang", a.lang],
                     os.path.join(P, "logs", f"words_{r}.log")))
        jobs.append((f"{r} faces", [PY, os.path.join(E, "face", "face_track.py"), dst, os.path.join(P, "face", f"{r}_faces.json"), "--pick", "biggest"],
                     os.path.join(P, "logs", f"faces_{r}.log")))
        jobs.append((f"{r} picture events", [PY, os.path.join(E, "qc", "events.py"), "scan", dst, "--whole", "--json", os.path.join(P, "ref", f"events_{r}.json")],
                     os.path.join(P, "logs", f"events_{r}.log")))
    with open(os.path.join(P, "ref", "NAMES.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(names) + "\n")
    if a.raw:
        cmd = [PY, os.path.join(E, "cut", "run.py"), a.raw] + ([a.script] if a.script else []) + [os.path.join(P, "edit")]
        jobs.append(("the cut of the raw video", cmd, os.path.join(P, "logs", "cut.log")))
    # the heavy model steps (rea-video, whisper, the cut) two at a time; the light ones beside them
    with ThreadPoolExecutor(3) as ex:
        res = list(ex.map(lambda j: (j[0], run(j[1], j[2]), j[2]), jobs))
    bad = 0
    for name, code, log in res:
        print(f"{'ok  ' if code == 0 else 'FAIL'} {name}" + ("" if code == 0 else f"  (see {log})"))
        bad += code != 0
    with open(os.path.join(P, "logs", "analyze.json"), "w", encoding="utf-8") as f:
        json.dump([dict(step=n, exit=c, log=l) for n, c, l in res], f, indent=1)
    print("project:", P)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
