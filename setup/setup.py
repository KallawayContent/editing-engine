"""setup.py -- installs everything Editing Engine needs, inside its own folder (no admin rights, nothing system-wide).
The first-run scripts (setup/setup.sh on a Mac, setup/setup.ps1 on Windows) make the Python environment and then run this file.
Safe to run again: each step checks first and skips what is done.

  .venv/          the Python packages (uv)          .tools/         uv, ffmpeg + ffprobe, Node.js (when the computer has none)
  models/         the AI models (about 3-5 GB)      .local/         this computer's settings (config.json) and caches
  templates/remotion/node_modules                   the Remotion packages (one copy, linked into every video project)

Options: --no-models (skip the model downloads), --all-models (also the B-roll ranking model, 4.5 GB, else it downloads on first use),
--no-skill-link (do not link the skill into ~/.claude/skills (Claude Code) and ~/.agents/skills (Codex)), --cpu (no NVIDIA build of torch).
"""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "engine"))
import paths  # noqa: E402

IS_WIN, IS_MAC = paths.IS_WIN, paths.IS_MAC
TOOLS = paths.TOOLS
BIN = os.path.join(TOOLS, "bin")
TORCH = "2.11.0"                     # torch + torchaudio of the same release: the word aligner (torchaudio forced_align) needs a match
SAM2_ZIP = "https://github.com/facebookresearch/sam2/archive/2b90b9f5ceec907a1c18123530e92e794ad901a4.zip"
REA_ZIP = "https://github.com/JuneYaooo/rea-video/archive/ac470773188574833b839be17abee6162201ddf9.zip"
MODELS = {   # name: (relative path under models/, url, about MB, when)
    "whisper": ("whisper/ggml-large-v3-turbo-q5_0.bin", "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin", 574, "always"),
    "sam2 small": ("sam2/sam2.1_hiera_small.pt", "https://dl.fbaipublicfiles.com/segment_anything_2/092824/sam2.1_hiera_small.pt", 184, "always"),
    "sam2 large": ("sam2/sam2.1_hiera_large.pt", "https://dl.fbaipublicfiles.com/segment_anything_2/092824/sam2.1_hiera_large.pt", 898, "gpu"),
    "person mask": ("mediapipe/selfie_segmenter.tflite",
                    "https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_segmenter/float16/latest/selfie_segmenter.tflite", 1, "always"),
}
HF_MODELS = {"laion/larger_clap_general": "always", "laion/clap-htsat-unfused": "always", "google/siglip2-so400m-patch14-384": "all"}


def say(*a):
    print("[setup]", *a, flush=True)


def run(cmd, env=None, cwd=None, check=True):
    say("$", " ".join(str(c) for c in cmd)[:220])
    r = subprocess.run([str(c) for c in cmd], env=env, cwd=cwd)
    if check and r.returncode:
        raise SystemExit(f"[setup] FAILED (exit {r.returncode}): {' '.join(str(c) for c in cmd)[:300]}")
    return r.returncode


def download(url, dst, label=None):
    """A download with a resume, a progress line every 10 %, and an atomic rename (a half file never looks done)."""
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        return dst
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    part = dst + ".part"
    for attempt in range(5):
        try:
            have = os.path.getsize(part) if os.path.exists(part) else 0
            req = urllib.request.Request(url, headers={"User-Agent": "editing-engine-setup", **({"Range": f"bytes={have}-"} if have else {})})
            with urllib.request.urlopen(req, timeout=60) as r:
                if have and r.status != 206:
                    have = 0
                total = int(r.headers.get("Content-Length") or 0) + have
                mode = "ab" if have else "wb"
                got, step = have, 0.1
                with open(part, mode) as f:
                    while True:
                        b = r.read(1 << 20)
                        if not b:
                            break
                        f.write(b); got += len(b)
                        if total and got / total >= step:
                            say(f"  {label or os.path.basename(dst)}: {int(100 * got / total)} % of {total / 1e6:.0f} MB"); step += 0.1
            os.replace(part, dst)
            return dst
        except Exception as e:  # network trouble: wait and resume
            say(f"  download error ({e}); retry {attempt + 1} / 5"); time.sleep(5 * (attempt + 1))
    raise SystemExit(f"[setup] could not download {url}")


def uv():
    for p in (os.path.join(BIN, "uv" + paths.EXE), shutil.which("uv")):
        if p and os.path.exists(p):
            return p
    raise SystemExit("[setup] uv is missing: run setup/setup.sh (Mac) or setup/setup.ps1 (Windows), not this file alone")


def pip(*args, env=None):
    run([uv(), "pip", "install", "--python", sys.executable, *args], env=env)


def has_nvidia():
    return bool(shutil.which("nvidia-smi")) and subprocess.run(["nvidia-smi"], capture_output=True).returncode == 0


def step_python(a):
    say("1/7 Python packages")
    if IS_WIN and not a.cpu and has_nvidia():
        say("  an NVIDIA card: the CUDA build of torch")
        pip(f"torch=={TORCH}", f"torchaudio=={TORCH}", "torchvision", "--index-url", "https://download.pytorch.org/whl/cu126")
    else:
        pip(f"torch=={TORCH}", f"torchaudio=={TORCH}", "torchvision")
    pip("-r", os.path.join(HERE, "requirements.txt"))
    env = dict(os.environ, SAM2_BUILD_CUDA="0", SAM2_BUILD_ALLOW_ERRORS="1")
    pip("--no-build-isolation", f"SAM-2 @ {SAM2_ZIP}", env=env)
    pip(f"rea-video @ {REA_ZIP}")
    # mediapipe brings opencv-contrib-python and rea-video brings opencv-python-headless: both write the same cv2 folder.
    # Put the contrib files back last, so cv2 is one complete copy (contrib has every module the others have).
    from importlib import metadata
    try:
        v = metadata.version("opencv-contrib-python")
        pip("--reinstall", "--no-deps", f"opencv-contrib-python=={v}")
    except metadata.PackageNotFoundError:
        pass


def ffmpeg_ok(exe):
    if not exe:
        return False
    try:
        enc = subprocess.run([exe, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return False
    return "libx264" in enc and "libvpx-vp9" in enc


def step_ffmpeg():
    say("2/7 ffmpeg")
    mine = os.path.join(BIN, "ffmpeg" + paths.EXE)
    if ffmpeg_ok(mine) and os.path.exists(os.path.join(BIN, "ffprobe" + paths.EXE)):
        say("  ffmpeg ready (Editing Engine's own copy)"); return
    sys_ff = shutil.which("ffmpeg")
    if ffmpeg_ok(sys_ff) and shutil.which("ffprobe"):
        say(f"  ffmpeg ready (this computer's: {sys_ff})"); return
    os.makedirs(BIN, exist_ok=True)
    tmp = os.path.join(TOOLS, "dl"); os.makedirs(tmp, exist_ok=True)
    if IS_WIN:
        z = download("https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip",
                     os.path.join(tmp, "ffmpeg-win64.zip"), "ffmpeg")
        with zipfile.ZipFile(z) as zf:
            for n in zf.namelist():
                if n.endswith(("/bin/ffmpeg.exe", "/bin/ffprobe.exe")):
                    with zf.open(n) as s, open(os.path.join(BIN, os.path.basename(n)), "wb") as d:
                        shutil.copyfileobj(s, d)
    elif IS_MAC:
        arch = "arm64" if platform.machine() == "arm64" else "amd64"
        for tool in ("ffmpeg", "ffprobe"):
            z = download(f"https://ffmpeg.martin-riedl.de/redirect/latest/macos/{arch}/release/{tool}.zip", os.path.join(tmp, f"{tool}-mac.zip"), tool)
            with zipfile.ZipFile(z) as zf:
                zf.extract(tool, BIN)
            os.chmod(os.path.join(BIN, tool), 0o755)
    else:
        raise SystemExit("[setup] Linux: install ffmpeg with your package manager (it needs libx264 + libvpx-vp9)")
    if not ffmpeg_ok(mine):
        raise SystemExit("[setup] the downloaded ffmpeg does not run or lacks libx264 / libvpx-vp9")
    shutil.rmtree(tmp, ignore_errors=True)
    say("  ffmpeg ready (downloaded into .tools/bin)")


def node_version(exe):
    try:
        v = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=20).stdout.strip().lstrip("v")
        return tuple(int(x) for x in v.split(".")[:2])
    except Exception:
        return None


def node_dir():
    return os.path.join(TOOLS, "node") if IS_WIN else os.path.join(TOOLS, "node", "bin")


def node_arch(exe):
    try:
        return subprocess.run([exe, "-p", "process.arch"], capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        return ""


def node_fits(exe):
    """Node.js 18 or newer; on Windows an x64 build (Remotion has no Windows ARM build: an ARM PC runs the x64 one by emulation)."""
    return bool(exe) and os.path.exists(exe) and (node_version(exe) or (0,)) >= (18, 0) and (not IS_WIN or node_arch(exe) == "x64")


def step_node():
    say("3/7 Node.js (for Remotion)")
    mine = os.path.join(node_dir(), "node" + paths.EXE)
    if node_fits(mine):
        say("  Node.js ready (Editing Engine's own copy)"); return
    sys_node = shutil.which("node")
    if node_fits(sys_node):
        say(f"  Node.js ready (this computer's: {sys_node})"); return
    if sys_node:
        say(f"  this computer's Node.js ({sys_node}) is too old or not x64: Editing Engine downloads its own copy")
    idx = json.load(urllib.request.urlopen(urllib.request.Request("https://nodejs.org/dist/index.json", headers={"User-Agent": "editing-engine-setup"}), timeout=60))
    rel = next(r for r in idx if r.get("lts") and r["version"].startswith("v22."))
    v = rel["version"]
    tmp = os.path.join(TOOLS, "dl"); os.makedirs(tmp, exist_ok=True)
    dst = os.path.join(TOOLS, "node")
    shutil.rmtree(dst, ignore_errors=True)
    if IS_WIN:
        name = f"node-{v}-win-x64"
        z = download(f"https://nodejs.org/dist/{v}/{name}.zip", os.path.join(tmp, name + ".zip"), "Node.js")
        with zipfile.ZipFile(z) as zf:
            zf.extractall(TOOLS)
        os.replace(os.path.join(TOOLS, name), dst)
    else:
        arch = "arm64" if platform.machine() == "arm64" else "x64"
        name = f"node-{v}-darwin-{arch}" if IS_MAC else f"node-{v}-linux-x64"
        t = download(f"https://nodejs.org/dist/{v}/{name}.tar.gz", os.path.join(tmp, name + ".tar.gz"), "Node.js")
        with tarfile.open(t) as tf:
            tf.extractall(TOOLS)
        os.replace(os.path.join(TOOLS, name), dst)
    shutil.rmtree(tmp, ignore_errors=True)
    say(f"  Node.js {v} ready (downloaded into .tools/node)")


def npm_exe(name):
    mine = os.path.join(node_dir(), name + (".cmd" if IS_WIN else ""))
    return mine if os.path.exists(mine) else (shutil.which(name + ".cmd") if IS_WIN else None) or shutil.which(name)


def step_remotion():
    say("4/7 Remotion (the video renderer) in templates/remotion")
    T = os.path.join(ROOT, "templates", "remotion")
    env = dict(os.environ); env["PATH"] = os.pathsep.join([node_dir(), BIN, env.get("PATH", "")])
    env["REMOTION_TELEMETRY_DISABLED"] = "1"
    lock = os.path.exists(os.path.join(T, "package-lock.json"))
    if not os.path.isdir(os.path.join(T, "node_modules", "remotion")):
        run([npm_exe("npm"), "ci" if lock else "install", "--no-audit", "--no-fund", "--loglevel=error"], env=env, cwd=T)
    run([npm_exe("npx"), "remotion", "browser", "ensure"], env=env, cwd=T)


def gpu():
    try:
        import torch
        return torch.cuda.is_available() or (IS_MAC and torch.backends.mps.is_available())
    except Exception:
        return False


def step_models(a):
    say("5/7 AI models (into models/)")
    if a.no_models:
        say("  skipped (--no-models)"); return
    big = gpu()
    for name, (rel, url, mb, when) in MODELS.items():
        if when == "gpu" and not big:
            say(f"  {name}: skipped (no GPU here; the small model is used)"); continue
        p = paths.model(*rel.split("/"))
        if not os.path.exists(p):
            say(f"  {name}: downloading about {mb} MB")
        download(url, p, name)
    from huggingface_hub import snapshot_download
    for repo, when in HF_MODELS.items():
        if when == "all" and not a.all_models:
            say(f"  {repo}: downloads on first use (or run the setup with --all-models)"); continue
        # the CLAP repos hold only pytorch_model.bin; SigLIP 2 holds safetensors (no .bin, so no double download)
        snapshot_download(repo, allow_patterns=["*.json", "*.safetensors", "*.txt", "*.model", "*.bin"])
        say(f"  {repo}: ready")
    # the word aligner (wav2vec 2.0) lives in TORCH_HOME (models/torch)
    run([sys.executable, "-c", "import sys; sys.path.insert(0, r'%s'); import paths, torchaudio; torchaudio.pipelines.WAV2VEC2_ASR_BASE_960H.get_model(); print('aligner ready')"
         % os.path.join(ROOT, "engine")])


def link(src, dst):
    """dst -> src (a folder link). Mac: a symbolic link. Windows: a directory junction (no admin rights needed)."""
    if os.path.lexists(dst):
        real = os.path.realpath(dst)
        if os.path.normcase(real) == os.path.normcase(os.path.realpath(src)):
            return "ready"
        return f"NOT CHANGED: {dst} exists and is another skill (rename it, then run the setup again)"
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if IS_WIN:
        r = subprocess.run(["cmd", "/c", "mklink", "/J", dst, src], capture_output=True, text=True)
        return "linked" if r.returncode == 0 else "FAILED: " + (r.stdout + r.stderr).strip()
    os.symlink(src, dst)
    return "linked"


def step_skill(a):
    say("6/7 the agent skill")
    skill = os.path.join(ROOT, "skill")
    with open(os.path.join(skill, "ENGINE_PATH.txt"), "w", encoding="utf-8") as f:
        f.write(ROOT + "\n")
    if a.no_skill_link:
        say("  skill link skipped (--no-skill-link)"); return
    for name, d in skill_dirs():
        say(f"  {name}: {d}: {link(skill, d)}")


def skill_dirs():
    """Where the agents look for user skills: Claude Code ~/.claude/skills; Codex ~/.agents/skills (Codex's current place; it follows links)."""
    home = os.path.expanduser("~")
    return [("Claude Code", os.path.join(home, ".claude", "skills", "editing-engine")),
            ("Codex", os.path.join(home, ".agents", "skills", "editing-engine"))]


def step_config():
    say("7/7 settings (.local/config.json)")
    os.makedirs(paths.LOCAL, exist_ok=True)
    p = os.path.join(paths.LOCAL, "config.json")
    c = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    c.setdefault("sounds_dir", None)
    c.setdefault("music_dir", None)
    c.setdefault("output_dir", os.path.join(os.path.expanduser("~"), "Editing Engine Videos"))
    json.dump(c, open(p, "w", encoding="utf-8"), indent=1)
    os.makedirs(c["output_dir"], exist_ok=True)
    subprocess.run([sys.executable, os.path.join(ROOT, "engine", "inbox", "inbox.py"), "show"], capture_output=True)   # makes the inbox folders
    say(f"  videos go to {c['output_dir']}; your own sound / music folders: tell the agent, or edit {p}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-models", action="store_true"); ap.add_argument("--all-models", action="store_true")
    ap.add_argument("--no-skill-link", action="store_true"); ap.add_argument("--cpu", action="store_true")
    ap.add_argument("--only", help="run one step: python, ffmpeg, node, remotion, models, skill, config")
    a = ap.parse_args()
    t0 = time.time()
    steps = dict(python=lambda: step_python(a), ffmpeg=step_ffmpeg, node=step_node, remotion=step_remotion, models=lambda: step_models(a),
                 skill=lambda: step_skill(a), config=step_config)
    for k, fn in steps.items():
        if a.only and k != a.only:
            continue
        fn()
    say(f"done in {(time.time() - t0) / 60:.1f} min. Now the check:")
    r = subprocess.run([sys.executable, os.path.join(HERE, "doctor.py"), "--quick"])
    sys.exit(r.returncode)


if __name__ == "__main__":
    main()
