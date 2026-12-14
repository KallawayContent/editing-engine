"""new_project.py PROJECT_DIR [--video CUT.mp4] [--size 1080x1920]
MAKE A NEW REMOTION PROJECT for one video, from templates/remotion: PROJECT_DIR/remotion/.
- The template's node_modules (setup installs them once) are LINKED, not copied: a new project takes seconds and no disk space.
- --video: the cut video goes to public/v/cut.mp4, and the plan gets its frame rate and length. The plan's size stays 1080 x 1920
  (a vertical video) unless --size says otherwise; a horizontal cut is cropped by "video_fit": "cover" around "video_focus".
- public/img/sample.png = a plain test picture for the sample card.
Then: edit public/plan.json + src/ (the devices of the look), preview with `npx remotion studio` in that folder, render with `ee render`."""
import argparse, json, os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); import paths  # noqa: E402

TPL = os.path.join(paths.ROOT, "templates", "remotion")


def link_dir(src, dst):
    if os.path.lexists(dst):
        return
    if paths.IS_WIN:
        r = subprocess.run(["cmd", "/c", "mklink", "/J", dst, src], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit("could not link node_modules: " + r.stdout + r.stderr)
    else:
        os.symlink(src, dst)


def probe(v):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate,nb_frames:format=duration",
                        "-of", "json", v], capture_output=True, text=True)
    j = json.loads(r.stdout or "{}"); s = (j.get("streams") or [{}])[0]
    num, den = (s.get("r_frame_rate") or "30/1").split("/"); fps = float(num) / float(den or 1)
    dur = float(j.get("format", {}).get("duration") or 0)
    return f"{num}/{den}", fps, int(round(dur * fps))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("project"); ap.add_argument("--video"); ap.add_argument("--size", default="1080x1920")
    a = ap.parse_args()
    out = os.path.join(os.path.abspath(a.project), "remotion")
    if os.path.exists(os.path.join(out, "package.json")):
        sys.exit(f"{out} exists already")
    if not os.path.isdir(os.path.join(TPL, "node_modules")):
        sys.exit("the template has no node_modules: run the setup again (it runs npm install in templates/remotion)")
    shutil.copytree(TPL, out, ignore=shutil.ignore_patterns("node_modules", "out", ".remotion"))
    link_dir(os.path.join(TPL, "node_modules"), os.path.join(out, "node_modules"))
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (800, 450), (40, 44, 52)); d = ImageDraw.Draw(im)
    for i in range(0, 800, 40):
        d.rectangle([i, 0, i + 20, 450], fill=(52, 58, 70))
    im.save(os.path.join(out, "public", "img", "sample.png"))
    plan_p = os.path.join(out, "public", "plan.json"); plan = json.load(open(plan_p, encoding="utf-8"))
    w, h = (int(x) for x in a.size.lower().split("x")); plan["width"], plan["height"] = w, h
    if a.video:
        shutil.copy2(a.video, os.path.join(out, "public", "v", "cut.mp4"))
        rate, fps, n = probe(a.video)
        plan["fps"] = round(fps, 6) if abs(fps - round(fps)) > 1e-6 else int(round(fps)); plan["frames"] = max(1, n)
        plan["zooms"] = [z for z in plan.get("zooms", []) if z["to"] <= n]
    json.dump(plan, open(plan_p, "w", encoding="utf-8"), indent=1)
    print("project:", out)


if __name__ == "__main__":
    main()
