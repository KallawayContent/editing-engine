"""older_versions.py FOLDER [--dry] [--into "Older Versions"] -- THE NEWEST VERSION ALONE ON TOP (engine/process).

Run it after every delivery of a new version. Every top-level video file of an OLDER version number moves into FOLDER/Older Versions/.
- The version of a file = the number after a "v" that stands alone: "v3", "v12", "v2b" (= 2), "new v13" (= 13), "v1.5" (= 1.5).
  The highest number stays on top, with ALL its files (Instagram + TikTok + the letters A/B/B2 of that version).
- Folders (hooks/, parts/, Clip picks/, older rounds/ ...) and files without a version number stay where they are.
- Nothing is deleted. A file of the same name in Older Versions/ is never overwritten (the move is skipped and reported).
- Video files = .mp4 .mov .m4v .webm (case-insensitive).
Why: a delivery folder is easy to review when the newest version is alone on top and all the other versions sit in one folder.
Options: --into (another folder name), --dry, --json (a JSON line per move); exit code 2 when there is nothing versioned.
Run: ee older FOLDER
Licence: Python standard library."""
import json, os, re, shutil, sys

VIDEO = (".mp4", ".mov", ".m4v", ".webm")
VER = re.compile(r"(?:^|[\s_\-(\[])v(\d+(?:\.\d+)?)[a-z]?\d*(?=$|[\s_\-)\].])", re.I)


def version_of(name):
    m = VER.findall(os.path.splitext(name)[0])
    return float(m[-1]) if m else None


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__); sys.exit(2)
    D = os.path.abspath(a[0]); dry = "--dry" in a; js = "--json" in a
    into = a[a.index("--into") + 1] if "--into" in a else "Older Versions"
    vids = [f for f in os.listdir(D) if f.lower().endswith(VIDEO) and os.path.isfile(os.path.join(D, f)) and not f.startswith(".")]
    ver = {f: v for f in vids if (v := version_of(f)) is not None}
    if not ver:
        print("no versioned video files in", D); sys.exit(2)
    top = max(ver.values()); O = os.path.join(D, into)
    for f, v in sorted(ver.items(), key=lambda x: (x[1], x[0])):
        if v >= top:
            print(json.dumps({"stays": f}) if js else "stays: " + f); continue
        dst = os.path.join(O, f)
        if os.path.exists(dst):
            print(json.dumps({"skip": f, "why": "exists"}) if js else "SKIP (already in " + into + "): " + f); continue
        print(json.dumps({"move": f, "dry": dry}) if js else ("would move: " if dry else "moved: ") + f)
        if not dry:
            os.makedirs(O, exist_ok=True)
            shutil.move(os.path.join(D, f), dst)


if __name__ == "__main__":
    main()
