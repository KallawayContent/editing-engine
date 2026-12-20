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


# ---------------------------------------------------------------- Windows: file names with letters outside ASCII
# Some native libraries (OpenCV's imread / imwrite, whisper.cpp's model load, MediaPipe) open files with the Windows "ANSI" code page.
# A path with "é" or "ü" (a user name like "Renée") then fails. The helpers below give those libraries an ASCII path or the bytes.

def is_ascii(p):
    try:
        str(p).encode("ascii")
        return True
    except UnicodeEncodeError:
        return False


def _short_path(p):
    """The Windows 8.3 short name of an existing file (a folder "Renée" -> "RENE~1"), or None when the drive has no short names."""
    try:
        import ctypes
        from ctypes import wintypes
        f = ctypes.windll.kernel32.GetShortPathNameW
        f.argtypes, f.restype = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD], wintypes.DWORD
        n = f(str(p), None, 0)
        if not n:
            return None
        buf = ctypes.create_unicode_buffer(n)
        f(str(p), buf, n)
        return buf.value if buf.value and is_ascii(buf.value) else None
    except Exception:
        return None


def ascii_cache_dir():
    """A folder with an ASCII path for copies of files whose own path is not ASCII (Windows only)."""
    for base in (ROOT if is_ascii(ROOT) else None, os.environ.get("PUBLIC"), os.environ.get("SystemDrive", "C:") + os.sep):
        if not base or not is_ascii(base):
            continue
        d = os.path.join(base, ".local", "ascii") if base == ROOT else os.path.join(base, "editing-engine-cache")
        try:
            os.makedirs(d, exist_ok=True)
            return d
        except OSError:
            continue
    raise OSError("no folder with an ASCII path can be written on this computer")


def ascii_path(p):
    """An ASCII path to the same file, for a native library. Not Windows, or already ASCII: p itself. Else the short 8.3 name,
    else a hard link (or a copy) in ascii_cache_dir(), made once and kept while the file does not change."""
    p = str(p)
    if not IS_WIN or is_ascii(p) or not os.path.exists(p):
        return p
    s = _short_path(p)
    if s:
        return s
    import hashlib
    import shutil
    st = os.stat(p)
    key = hashlib.sha1(f"{os.path.abspath(p)}|{st.st_size}|{int(st.st_mtime)}".encode("utf-8")).hexdigest()[:16]
    dst = os.path.join(ascii_cache_dir(), key + os.path.splitext(p)[1].encode("ascii", "ignore").decode())
    if not os.path.exists(dst):
        tmp = dst + ".part"
        try:
            os.link(p, tmp)
        except OSError:
            shutil.copy2(p, tmp)
        os.replace(tmp, dst)
    return dst


def read_bytes(p):
    with open(p, "rb") as f:
        return f.read()


def face_detector_yn(model_path, size, score=0.6, nms=0.3, top_k=5000):
    """OpenCV's YuNet face detector, loaded from the model's bytes (works with any path)."""
    import cv2
    import numpy as np
    return cv2.FaceDetectorYN.create("onnx", np.frombuffer(read_bytes(model_path), np.uint8), np.zeros(0, np.uint8),
                                     tuple(int(v) for v in size), score, nms, top_k)


def _patch_cv2():
    """Windows: cv2.imread / imwrite / VideoCapture accept any path (the bytes go through numpy; a video gets ascii_path)."""
    import cv2
    import numpy as np
    if getattr(cv2, "_ee_patched", False):
        return
    imread0, imwrite0, cap0 = cv2.imread, cv2.imwrite, cv2.VideoCapture

    def imread(filename, flags=cv2.IMREAD_COLOR):
        if isinstance(filename, str) and not is_ascii(filename):
            try:
                data = np.fromfile(filename, np.uint8)
            except OSError:
                return None
            return cv2.imdecode(data, flags) if data.size else None
        return imread0(filename, flags)

    def imwrite(filename, img, params=None):
        if isinstance(filename, str) and not is_ascii(filename):
            ok, buf = cv2.imencode(os.path.splitext(filename)[1] or ".png", img, params if params is not None else [])
            if ok:
                buf.tofile(filename)
            return bool(ok)
        return imwrite0(filename, img, params) if params is not None else imwrite0(filename, img)

    def VideoCapture(*a, **k):
        if a and isinstance(a[0], str) and not is_ascii(a[0]):
            a = (ascii_path(a[0]),) + tuple(a[1:])
        return cap0(*a, **k)

    cv2.imread, cv2.imwrite, cv2.VideoCapture = imread, imwrite, VideoCapture
    cv2._ee_patched = True


if IS_WIN:
    try:
        import importlib.util
        if importlib.util.find_spec("cv2") is not None:
            _patch_cv2()
    except Exception:  # cv2 not installed yet (the setup), or broken: the doctor reports it
        pass
