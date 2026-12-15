"""render.py REMOTION_DIR NAME [--plan PLAN.json] [--frames 0-89] [--mixes MIX_DIR] [--out OUT_DIR]
RENDER AN EDITING ENGINE VIDEO: Remotion renders the "Main" composition with no sound, then ffmpeg puts each mix on it.
- PLAN: a plan file (default: REMOTION_DIR/public/plan.json). With --props a plan MERGES over the default plan: write every key.
- MIX_DIR: the folder of `ee mix` (mix_music.wav, mix_nomusic.wav). Out: NAME_silent.mp4, NAME_music.mp4, NAME_nomusic.mp4 in OUT_DIR
  (default: REMOTION_DIR/../renders). With --frames A-B the mixes are cut to the same stretch.
Logs: OUT_DIR/NAME.log."""
import argparse, json, os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); import paths  # noqa: E402


def fps_of(plan):
    f = plan.get("fps", 30)
    if isinstance(f, str) and "/" in f:
        a, b = f.split("/"); return float(a) / float(b)
    return float(f)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("remotion"); ap.add_argument("name"); ap.add_argument("--plan"); ap.add_argument("--frames")
    ap.add_argument("--mixes"); ap.add_argument("--out")
    a = ap.parse_args()
    R = os.path.abspath(a.remotion); O = os.path.abspath(a.out or os.path.join(R, "..", "renders")); os.makedirs(O, exist_ok=True)
    plan_p = os.path.abspath(a.plan or os.path.join(R, "public", "plan.json")); plan = json.load(open(plan_p, encoding="utf-8"))
    npx = shutil.which("npx.cmd" if paths.IS_WIN else "npx") or shutil.which("npx")
    if not npx:
        sys.exit("no npx: run the setup again (it installs Node.js)")
    silent = os.path.join(O, f"{a.name}_silent.mp4")
    cmd = [npx, "remotion", "render", "src/index.ts", "Main", silent, f"--props={plan_p}", "--muted", "--log=error"]
    if a.frames:
        cmd.append(f"--frames={a.frames}")
    log = os.path.join(O, f"{a.name}.log")
    with open(log, "w", encoding="utf-8") as f:
        r = subprocess.run(cmd, cwd=R, stdout=f, stderr=subprocess.STDOUT, shell=False)
    if r.returncode:
        print(open(log, encoding="utf-8", errors="replace").read()[-3000:]); sys.exit(f"RENDER FAIL {a.name} (log: {log})")
    ss = 0.0
    if a.frames:
        ss = int(a.frames.split("-")[0]) / fps_of(plan)
    made = [silent]
    if a.mixes:
        for m in ("music", "nomusic"):
            wav = os.path.join(a.mixes, f"mix_{m}.wav")
            if not os.path.exists(wav):
                continue
            dst = os.path.join(O, f"{a.name}_{m}.mp4")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", silent, "-ss", f"{ss:.4f}", "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                            "-c:a", "aac", "-b:a", "256k", "-shortest", dst], check=True)
            made.append(dst)
    n = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=nb_read_frames", "-of",
                        "csv=p=0", silent], capture_output=True, text=True).stdout.strip()
    print(f"render {a.name} done: {n} frames"); print("\n".join(made))


if __name__ == "__main__":
    main()
