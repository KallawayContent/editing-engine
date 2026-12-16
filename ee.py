"""ee.py -- THE ONE COMMAND that runs every Editing Engine tool, the same way on a Mac and on Windows.

  Mac:      ~/editing-engine/ee <tool> [arguments]
  Windows:  %USERPROFILE%\\editing-engine\\ee.cmd <tool> [arguments]

It runs the tool with the Editing Engine Python, with ffmpeg + Node.js on the PATH, UTF-8 text, and the model folder set.
`ee list` prints every tool. `ee <path/to/a/script.py> ...` runs any script with the same Python and settings.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
E = os.path.join(ROOT, "engine")

TOOLS = {
    # name: (script, what it does)
    "doctor":     ("setup/doctor.py", "check that every part of Editing Engine works on this computer"),
    "update":     ("setup/update.py", "download the newest Editing Engine and run the setup again"),
    "creatorsounds": ("engine/sound/creator_sounds.py", "the creator's sound pack: links, price, install the downloaded files into the jobs"),
    "inbox":      ("engine/inbox/inbox.py", "where a new user puts the inspiration videos + the raw video (show / open / get LINK / new NAME)"),
    "analyze":    ("engine/analyze/analyze.py", "break down an inspiration video: shots, text, stems (voice / music / effects), words"),
    "transcribe": ("engine/cut/transcribe.py", "every word of a video with exact times (local whisper + a forced aligner)"),
    "cut":        ("engine/cut/run.py", "raw takes -> a clean cut: best take of each line, no long pauses, no cut inside a word"),
    "faces":      ("engine/face/face_track.py", "the face (box, chin, forehead) on every frame of a video"),
    "layout":     ("engine/face/face_layout.py", "a reframe that keeps the face at a target place"),
    "zoom":       ("engine/zoom/zoom_plan.py", "punch-ins on cut frames, holds between them"),
    "events":     ("engine/qc/events.py", "when each picture / card / full-frame cut-in happens (scan one video or pair two)"),
    "ink":        ("engine/qc/ink_trace.py", "how each text comes in: cut, fade, flicker, type-on, rise"),
    "layoutdiff": ("engine/qc/layout_diff.py", "places, sizes and gaps: the inspiration video vs ours"),
    "still":      ("engine/qc/still_time.py", "how long the graphics stand still: the inspiration video vs ours (FAIL = ours much longer)"),
    "qc":         ("engine/qc/qc.py", "the QC of a render: safe zones, text touching text, faces covered, sounds, loudness"),
    "ocr":        ("engine/ocr/visionscan.py", "text lines + faces on images (Apple Vision on a Mac, RapidOCR on Windows)"),
    "refsounds":  ("engine/sound/event_sounds.py", "is there a sound at each picture event of the inspiration videos"),
    "levels":     ("engine/sound/levels.py", "sound levels vs the voice (ref / take / bed)"),
    "sortsounds": ("engine/sound/sort_library.py", "sort the user's own sound folder into the engine's sound jobs"),
    "mix":        ("engine/sound/mix.py", "voice + sound effects + music -> the two mixes (with / without music)"),
    "music":      ("engine/music/match_music.py", "the songs of a folder closest to the inspiration video's music"),
    "matte":      ("engine/matte/sam2_matte.py", "the person cut-out (SAM 2) of a video, as PNGs + a transparent WebM"),
    "picks":      ("engine/broll/clip_picks.py", "Pinterest B-roll folders (logged out) with a YES folder each, for the user to pick"),
    "pinterest":  ("engine/broll/pinterest.py", "a logged-out Pinterest search / download"),
    "keys":       ("engine/broll/stock.py", "save your free B-roll keys (Pixabay, Apify): the fallback when Pinterest blocks"),
    "rank":       ("engine/broll/siglip_rank.py", "rank B-roll pictures against each line of the script (SigLIP 2)"),
    "look":       ("engine/broll/look.py", "grade a B-roll clip toward a look"),
    "sheets":     ("engine/broll/sheets.py", "contact sheets of picture folders"),
    "older":      ("engine/process/older_versions.py", "move older versions of a delivery into Older Versions/"),
    "trials":     ("engine/trials/trials.py", "Instagram trial reels: the versions file, the posting times, the winner (docs/TRIALS.md)"),
    "parts":      ("engine/process/parts_export.py", "short exports of each part of a video, or options side by side"),
    "render":     ("engine/render/render.py", "render a Remotion project and put the mixes on it"),
    "newproject": ("engine/render/new_project.py", "make a new Remotion project from the starter template"),
}


def env():
    e = dict(os.environ)
    e["PYTHONUTF8"] = "1"
    e["PYTHONIOENCODING"] = "utf-8"
    e.setdefault("PYTHONWARNINGS", "ignore")
    models = e.get("EDITING_ENGINE_MODELS") or os.path.join(ROOT, "models")
    e.setdefault("HF_HOME", os.path.join(models, "huggingface"))
    e.setdefault("TORCH_HOME", os.path.join(models, "torch"))
    e.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    e.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    bins = [os.path.join(ROOT, ".tools", "bin"), os.path.join(ROOT, ".tools", "node", "bin"), os.path.join(ROOT, ".tools", "node"),
            os.path.dirname(sys.executable)]
    e["PATH"] = os.pathsep.join([b for b in bins if os.path.isdir(b)] + [e.get("PATH", "")])
    e["EDITING_ENGINE_ROOT"] = ROOT
    return e


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help", "list"):
        print("Editing Engine tools (run: ee <tool> --help for the details of one tool):")
        for k, (s, d) in TOOLS.items():
            print(f"  {k:11s} {d}")
        return 0
    name, rest = argv[0], argv[1:]
    if name in TOOLS:
        script = os.path.join(ROOT, TOOLS[name][0])
    elif name.endswith(".py"):
        script = name if os.path.isabs(name) else os.path.join(os.getcwd(), name)
        if not os.path.exists(script) and os.path.exists(os.path.join(ROOT, name)):
            script = os.path.join(ROOT, name)          # a path inside the engine folder, e.g. `ee tests/smoke.py`
    else:
        print(f"no tool named {name!r}. Run `ee list`.")
        return 2
    if not os.path.exists(script):
        print(f"missing: {script}")
        return 2
    if rest and rest[0] in ("-h", "--help") and name in TOOLS:
        with open(script, encoding="utf-8") as f:
            src = f.read()
        if src.lstrip().startswith('"""'):
            print(src.split('"""')[1].strip())
            return 0
    return subprocess.call([sys.executable, script] + rest, env=env())


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
