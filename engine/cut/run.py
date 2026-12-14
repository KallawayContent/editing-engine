"""run.py RAW_VIDEO [SCRIPT.json|SCRIPT.txt] OUT_DIR -- the cut stage in one command: raw talking-head takes in, a clean cut out.
  1. transcribe.py  -> OUT_DIR/words.json (whisper + a forced aligner + onset refinement, all local and free)
  2. takes.py       -> OUT_DIR/takes.json (the best take of each line; with a script, or found from repeated wording with no script)
  3. cut.py         -> OUT_DIR/cut/timeline.json, voice.wav, rough_cut.mp4 (pauses out, no cut inside a word, every edge on a frame)
  4. checks.py      -> OUT_DIR/cut/checks.json + a printed list of failures (word edges, word drift, pauses heard, clip edges, frames)
Options (environment): ALIGNER=w2v-base (default, commercial use OK) | w2v-large | mms (non-commercial weights).
                       CUT_ARGS="--max-pause 0.15 ..." (passed to cut.py). STRICT=1 makes a failed check stop with exit 1.
"""
import os, shlex, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def step(n, name, args):
    print(f"== {n}/4 {name}", flush=True)
    r = subprocess.run([PY, os.path.join(HERE, args[0])] + args[1:])
    if r.returncode:
        sys.exit(r.returncode)


def main():
    a = sys.argv[1:]
    if len(a) == 2:
        raw, script, out = a[0], "", a[1]
    elif len(a) == 3:
        raw, script, out = a
    else:
        sys.exit("usage: run.py RAW_VIDEO [SCRIPT.json|SCRIPT.txt] OUT_DIR")
    if not os.path.isfile(raw):
        sys.exit(f"no file: {raw}")
    os.makedirs(out, exist_ok=True)
    os.environ["PYTHONWARNINGS"] = "ignore"
    step(1, "transcribe", ["transcribe.py", raw, out, "--aligner", os.environ.get("ALIGNER", "w2v-base")])
    step(2, "takes", ["takes.py", os.path.join(out, "words.json"), os.path.join(out, "takes.json")] + (["--script", script] if script else []))
    step(3, "cut", ["cut.py", os.path.join(out, "words.json"), os.path.join(out, "takes.json"), os.path.join(out, "cut")]
         + shlex.split(os.environ.get("CUT_ARGS", "")))
    step(4, "checks", ["checks.py", os.path.join(out, "cut", "timeline.json"), "--words", os.path.join(out, "words.json"),
                       "--json", os.path.join(out, "cut", "checks.json")] + (["--strict"] if os.environ.get("STRICT") else []))
    print("done:", os.path.join(out, "cut", "rough_cut.mp4"))


if __name__ == "__main__":
    main()
