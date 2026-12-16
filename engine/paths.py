"""paths.py -- where Editing Engine keeps its files on this computer (Mac or Windows). Every engine tool imports it first.

  ROOT    = the Editing Engine folder (the one that holds engine/, skill/, setup/)
  MODELS  = ROOT/models  (the model files that setup downloads: whisper, SAM 2 ...; env EDITING_ENGINE_MODELS moves it)
  LOCAL   = ROOT/.local  (config.json + caches; never in git)
  TOOLS   = ROOT/.tools  (ffmpeg, ffprobe and Node.js when setup had to download them; their bin folder goes first on PATH)

config.json (written by setup, edited by the user or the agent):
  {"sounds_dir": "<the user's sound-effect folder>", "music_dir": "<the user's music folder>", "output_dir": "<where finished work goes>"}
  + optional "aesthetic_file" (the aesthetic builder's style file, my-style-build-out.md) and "aesthetic_assets_dir" (its folder):
    when "aesthetic_file" is set, every B-roll search of `ee picks` runs in that look (engine/broll/clip_picks.py)

Import it from any engine tool with:
  sys.path.insert(0, <the engine folder>); import paths
"""
import json
import os
import platform
import sys

ENGINE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(ENGINE)
MODELS = os.environ.get("EDITING_ENGINE_MODELS") or os.path.join(ROOT, "models")
LOCAL = os.path.join(ROOT, ".local")
# the sound-job files (sound_jobs.json, the CLAP cache, the installed creator sounds); the tests point it at a test folder
SOUND_LOCAL = os.environ.get("EE_SOUND_LOCAL") or LOCAL
TOOLS = os.path.join(ROOT, ".tools")
IS_MAC = sys.platform == "darwin"
IS_WIN = os.name == "nt"
EXE = ".exe" if IS_WIN else ""


def _tool_bins():
    """The folders of the tools that setup downloaded (ffmpeg, Node.js). They go first on PATH, so that `ffmpeg` in any subprocess call
    finds them on a computer where the user has no ffmpeg of their own."""
    out = []
    for d in (os.path.join(TOOLS, "bin"), os.path.join(TOOLS, "node", "bin"), os.path.join(TOOLS, "node")):
        if os.path.isdir(d):
            out.append(d)
    return out


_bins = _tool_bins()
if _bins:
    os.environ["PATH"] = os.pathsep.join(_bins + [os.environ.get("PATH", "")])

# the model downloads (torch hub, Hugging Face) need the system certificates on a python.org or uv Python on a Mac
if IS_MAC and os.path.exists("/etc/ssl/cert.pem"):
    os.environ.setdefault("SSL_CERT_FILE", "/etc/ssl/cert.pem")
# Hugging Face downloads go into MODELS, so that one folder holds every model the engine uses
os.environ.setdefault("HF_HOME", os.path.join(MODELS, "huggingface"))
os.environ.setdefault("TORCH_HOME", os.path.join(MODELS, "torch"))
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")      # Windows without developer mode: copies instead of links, no warning
os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")          # a torch op that Apple's GPU lacks runs on the CPU instead of failing
# rea-video (the inspiration-video breakdown) keeps its models and its memory here too
os.environ.setdefault("REA_VIDEO_MODELS", os.path.join(MODELS, "rea-video"))
os.environ.setdefault("REA_VIDEO_HOME", os.path.join(LOCAL, "rea-video"))


def model(*parts):
    """The path of a model file inside MODELS."""
    return os.path.join(MODELS, *parts)


def config():
    """The user's settings (LOCAL/config.json); {} when setup has not written it yet."""
    p = os.path.join(LOCAL, "config.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return {}


def setting(key, default=None):
    v = config().get(key)
    return os.path.expanduser(v) if isinstance(v, str) else (default if v is None else v)


def device():
    """The torch device: Apple's GPU (mps) on a Mac, an NVIDIA GPU (cuda) on Windows when there is one, else the CPU."""
    import torch
    if IS_MAC and torch.backends.mps.is_available():
        return torch.device("mps")
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def device_name():
    try:
        return str(device())
    except Exception:
        return "cpu"


def python():
    """The Python of the engine (the one that runs this file)."""
    return sys.executable


def machine():
    return f"{platform.system()} {platform.machine()}"


def ui_font(size=22):
    """A plain system font for contact sheets and labels (Helvetica on a Mac, Arial / Segoe UI on Windows), else PIL's default."""
    from PIL import ImageFont
    for f in ("/System/Library/Fonts/Helvetica.ttc", "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/segoeui.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()
