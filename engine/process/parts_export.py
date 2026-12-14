"""parts_export.py -- SHORT EXPORTS FOR THE USER TO PICK FROM, cut from renders that exist (engine/process). No new render.

Mode 1, PARTS of one video (one short file for each part where the user chooses the pictures):
    ee parts parts RENDER.mp4 PARTS.json OUT_DIR [--prefix "video1"]
    PARTS.json = [{"name": "1", "start": 0.0, "end": 5.0}, {"name": "hook", "from": 0, "to": 149}, ...]   (seconds, or frames from/to inclusive)
    -> OUT_DIR/<prefix> part <name> (<start>-<end> s).mp4
Mode 2, OPTIONS side by side (one short export per option, the user says which one):
    ee parts options START END OUT_DIR --prefix "video1 hook" A.mp4 B.mp4 ...   [--names "pink" "blue" ...]
    -> OUT_DIR/<prefix> <LETTER> <name>.mp4 for each option render, the same span of each
The cut is frame-exact (decode + encode: libx264 CRF 17, AAC 192k, the source frame rate kept). A file this tool made earlier for the
same part / option is replaced; any other file is never touched. Exit 1 when a cut fails.
An option is its own Remotion render
(render only the span with `npx remotion render ... --frames=A-B`), then this tool names and collects the pieces.
Licence: Python standard library + ffmpeg (called as a program)."""
import json, os, re, subprocess, sys


def fps_of(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", p],
                       capture_output=True, text=True).stdout.strip()
    a, b = r.split("/")
    return float(a) / float(b)


def cut(src, a, b, dst):
    tmp = dst + ".part.mp4"
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.4f}", "-i", src, "-t", f"{b - a:.4f}", "-c:v", "libx264", "-crf", "17",
                        "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", tmp],
                       capture_output=True, text=True)
    if r.returncode or not os.path.exists(tmp):
        print("CUT FAILED", os.path.basename(dst), r.stderr[-300:]); return False
    os.replace(tmp, dst); return True


def main():
    a = sys.argv[1:]
    if len(a) < 4:
        print(__doc__); sys.exit(2)
    prefix = a[a.index("--prefix") + 1] if "--prefix" in a else ""
    bad = 0
    if a[0] == "parts":
        src, spec, out = a[1], a[2], a[3]
        os.makedirs(out, exist_ok=True)
        fps = fps_of(src)
        L = json.load(open(spec)); L = L["parts"] if isinstance(L, dict) else L
        for p in L:
            s = p["start"] if "start" in p else p["from"] / fps
            e = p["end"] if "end" in p else (p["to"] + 1) / fps
            stem = f"{prefix} part {p['name']}".strip()
            for old in os.listdir(out):   # this part's export of an earlier version
                if old.startswith(stem + " (") and re.search(r" s\)\.mp4$", old):
                    os.remove(os.path.join(out, old))
            dst = os.path.join(out, f"{stem} ({s:.1f}-{e:.1f} s).mp4")
            ok = cut(src, s, e, dst); bad += not ok
            if ok: print("part", p["name"], "->", dst)
    elif a[0] == "options":
        s, e, out = float(a[1]), float(a[2]), a[3]
        os.makedirs(out, exist_ok=True)
        rest = a[4:]
        names = []
        if "--names" in rest:
            i = rest.index("--names"); j = i + 1
            while j < len(rest) and not rest[j].startswith("--") and not rest[j].lower().endswith((".mp4", ".mov")):
                names.append(rest[j]); j += 1
            del rest[i:j]
        if "--prefix" in rest:
            i = rest.index("--prefix"); del rest[i:i + 2]
        for k, src in enumerate(rest):
            nm = names[k] if k < len(names) else os.path.splitext(os.path.basename(src))[0]
            dst = os.path.join(out, f"{prefix} {chr(65 + k)} {nm}.mp4".strip())
            ok = cut(src, s, e, dst); bad += not ok
            if ok: print(chr(65 + k), "->", dst)
    else:
        print(__doc__); sys.exit(2)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
