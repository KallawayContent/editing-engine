"""doctor.py [--quick] [--json OUT.json] -- CHECKS EVERY PART OF EDITING ENGINE ON THIS COMPUTER (run: ee doctor).
Each line: ok / MISSING / FAIL, and what to do. --quick does not load the big models (it checks that their files are there).
Exit 0 = every required part works; exit 1 = a required part is missing (the line says what to run)."""
import argparse
import importlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "engine"))
import paths  # noqa: E402

rows = []


def check(name, fn, required=True, fix="run the setup again"):
    try:
        info = fn()
        rows.append(dict(part=name, ok=True, info=str(info or ""), required=required))
    except Exception as e:  # report every failure, keep going
        rows.append(dict(part=name, ok=False, info=f"{type(e).__name__}: {str(e)[:160]}", required=required, fix=fix))


def imp(mod, attr=None):
    def f():
        m = importlib.import_module(mod)
        if attr:
            obj = m
            for part in attr.split("."):
                obj = getattr(obj, part)
        return getattr(m, "__version__", "")
    return f


def exe(name, args=("-version",), need=()):
    def f():
        p = shutil.which(name)
        if not p:
            raise FileNotFoundError(f"{name} is not on the PATH")
        out = subprocess.run([p, *args], capture_output=True, text=True, timeout=60)
        text = out.stdout + out.stderr
        for n in need:
            if n not in text:
                raise RuntimeError(f"{name} lacks {n}")
        return f"{p} {text.splitlines()[0][:60] if text else ''}"
    return f


def size(rel, mb):
    def f():
        p = paths.model(*rel.split("/"))
        if not os.path.exists(p):
            raise FileNotFoundError(p)
        s = os.path.getsize(p) / 1e6
        if s < mb * 0.9:
            raise RuntimeError(f"{p} is only {s:.0f} MB (a broken download? delete it and run the setup again)")
        return f"{s:.0f} MB"
    return f


def torch_info():
    import torch
    dev = paths.device()
    x = torch.ones(8, device=dev) * 2
    return f"torch {torch.__version__}, device {dev} ({float(x.sum())})"


def aligner():
    import torchaudio
    import torch
    em = torch.randn(1, 20, 5).log_softmax(-1)
    torchaudio.functional.forced_align(em, torch.tensor([[1, 2, 3]], dtype=torch.int32), blank=0)
    ck = os.path.join(os.environ["TORCH_HOME"], "hub", "checkpoints", "wav2vec2_fairseq_base_ls960_asr_ls960.pth")
    if not os.path.exists(ck):
        raise FileNotFoundError(ck)
    return f"torchaudio {torchaudio.__version__}, forced_align ok, wav2vec 2.0 model there"


def whisper_load():
    from pywhispercpp.model import Model
    Model(paths.ascii_path(paths.model("whisper", "ggml-large-v3-turbo-q5_0.bin")), redirect_whispercpp_logs_to=None)
    return "the model loads"


def ocr():
    r = subprocess.run([sys.executable, os.path.join(paths.ENGINE, "ocr", "visionscan.py"), "--self-test"], capture_output=True, text=True, timeout=300)
    if r.returncode:
        raise RuntimeError((r.stdout + r.stderr).strip()[-200:])
    return r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "ok"


def hf(repo, min_mb=300):
    def f():
        from huggingface_hub import scan_cache_dir
        for r in scan_cache_dir().repos:
            if r.repo_id == repo:
                if r.size_on_disk / 1e6 < min_mb:
                    raise RuntimeError(f"only {r.size_on_disk / 1e6:.0f} MB: not fully downloaded")
                return f"{r.size_on_disk / 1e6:.0f} MB"
        raise FileNotFoundError(f"{repo} is not downloaded yet")
    return f


def remotion():
    T = os.path.join(ROOT, "templates", "remotion", "node_modules", "remotion", "package.json")
    if not os.path.exists(T):
        raise FileNotFoundError("templates/remotion/node_modules is missing")
    return "remotion " + json.load(open(T, encoding="utf-8"))["version"]


def skill_link(d):
    """The skill link d points at this Editing Engine's skill/ folder (Claude Code: ~/.claude/skills, Codex: ~/.agents/skills)."""
    def f():
        p = os.path.join(ROOT, "skill", "ENGINE_PATH.txt")
        if not os.path.exists(p):
            raise FileNotFoundError(p)
        if not os.path.exists(d):
            raise FileNotFoundError(f"{d} is missing")
        if os.path.normcase(os.path.realpath(d)) != os.path.normcase(os.path.realpath(os.path.join(ROOT, "skill"))):
            raise RuntimeError(f"{d} is another editing-engine skill (rename it)")
        return d
    return f


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--quick", action="store_true"); ap.add_argument("--json")
    a = ap.parse_args()
    check("Python 3.10+", lambda: sys.version.split()[0] if sys.version_info >= (3, 10) else (_ for _ in ()).throw(RuntimeError(sys.version)))
    check("torch + GPU", torch_info)
    check("word aligner (torchaudio)", aligner)
    check("speech finder (silero-vad)", imp("silero_vad"))
    check("whisper (pywhispercpp)", imp("pywhispercpp.model"))
    check("whisper model", size("whisper/ggml-large-v3-turbo-q5_0.bin", 500))
    if not a.quick:
        check("whisper model loads", whisper_load)
    check("OpenCV", imp("cv2"))
    check("face tracker (mediapipe)", imp("mediapipe"))
    check("person cut-out (SAM 2)", imp("sam2.build_sam"))
    check("SAM 2 model (small)", size("sam2/sam2.1_hiera_small.pt", 170))
    check("SAM 2 model (large, GPU only)", size("sam2/sam2.1_hiera_large.pt", 850), required=False, fix="optional: the small model is used")
    check("person mask (Windows)", size("mediapipe/selfie_segmenter.tflite", 0.1), required=not paths.IS_MAC)
    check("text reader (OCR)", ocr if not a.quick else imp("rapidocr"))
    check("sound + music models (CLAP)", hf("laion/larger_clap_general"))
    check("sound + music models (CLAP 2)", hf("laion/clap-htsat-unfused"))
    check("B-roll ranking model (SigLIP 2)", hf("google/siglip2-so400m-patch14-384", 2000), required=False, fix="downloads on first use (4.5 GB)")
    check("audio (librosa, soundfile)", imp("librosa"))
    check("cut-out edges (pymatting)", imp("pymatting"))
    check("inspiration-video breakdown (rea-video)", imp("rea_video"))
    check("ffmpeg", exe("ffmpeg", need=("libx264", "libvpx")))
    check("ffprobe", exe("ffprobe"))
    check("Node.js", exe("node", ("--version",)))
    check("Remotion", remotion)
    check("settings (.local/config.json)", lambda: json.dumps(paths.config()) if paths.config() else (_ for _ in ()).throw(FileNotFoundError("no config")))
    home = os.path.expanduser("~")
    check("agent skill for Claude Code", skill_link(os.path.join(home, ".claude", "skills", "editing-engine")), required=False)
    check("agent skill for Codex (~/.agents/skills)", skill_link(os.path.join(home, ".agents", "skills", "editing-engine")), required=False)
    bad = [r for r in rows if not r["ok"] and r["required"]]
    for r in rows:
        mark = "ok     " if r["ok"] else ("MISSING" if r["required"] else "later  ")
        print(f"{mark} {r['part']:42s} {r['info'][:90]}" + ("" if r["ok"] else f"  -> {r.get('fix')}"))
    print(f"== {paths.machine()}: {len(rows) - len(bad)} / {len(rows)} parts ready" + (f"; {len(bad)} required part(s) missing" if bad else ""))
    if a.json:
        json.dump(rows, open(a.json, "w", encoding="utf-8"), indent=1)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
