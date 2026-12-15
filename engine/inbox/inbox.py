"""inbox.py [show | new NAME | get LINK [LINK ...]] -- WHERE A NEW USER PUTS THEIR VIDEOS (run: ee inbox ...).
The inbox = <output_dir>/_NEW VIDEO/ with two folders: "inspiration videos" (the videos whose editing style to copy) and "my raw video"
(the footage to edit). The user drags files in (Finder / File Explorer), or drags them into the agent's chat, or gives links.

  ee inbox show          the inbox path + what is in it (the agent reads this before it asks the user for files)
  ee inbox open          opens the inbox in Finder / File Explorer, so the user can drag files in
  ee inbox get LINK ...  downloads inspiration videos from links (TikTok, Instagram, YouTube, X), logged out, into "inspiration videos"
  ee inbox new NAME      moves the inbox's files into <output_dir>/NAME/ (inspiration/ + raw/) and empties the inbox for the next video
Links are downloaded with yt-dlp, logged out (never the user's cookies). Some Instagram posts need a login: then ask the user to save
the video on their phone or computer and drag the file in."""
import json, os, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import paths  # noqa: E402

VID = (".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".mts", ".mxf")


def inbox():
    base = paths.setting("output_dir") or os.path.join(os.path.expanduser("~"), "Editing Engine Videos")
    box = os.path.join(base, "_NEW VIDEO")
    for sub in ("inspiration videos", "my raw video"):
        os.makedirs(os.path.join(box, sub), exist_ok=True)
    note = os.path.join(box, "READ ME.txt")
    if not os.path.exists(note):
        with open(note, "w", encoding="utf-8") as f:
            f.write("1. Put the videos whose editing style you like into \"inspiration videos\" (1 to 8 videos, best: several of one creator).\n"
                    "2. Put the video you want edited into \"my raw video\" (one file, or all the takes of one video).\n"
                    "3. Tell your agent: \"edit my video\".\n")
    return box


def files(box, sub):
    d = os.path.join(box, sub)
    return sorted(os.path.join(d, f) for f in os.listdir(d) if f.lower().endswith(VID) and not f.startswith("."))


def main(a):
    box = inbox()
    cmd = a[0] if a else "show"
    if cmd == "show":
        ins, raw = files(box, "inspiration videos"), files(box, "my raw video")
        print(json.dumps(dict(inbox=box, inspiration_videos=ins, raw_videos=raw), indent=1))
    elif cmd == "open":
        opener = ["open", box] if paths.IS_MAC else ["explorer", box] if paths.IS_WIN else ["xdg-open", box]
        subprocess.run(opener); print(box)
    elif cmd == "get":
        out = os.path.join(box, "inspiration videos")
        for link in a[1:]:
            r = subprocess.run([sys.executable, "-m", "yt_dlp", "--no-playlist", "-f", "mp4/bestvideo*+bestaudio/best", "--merge-output-format", "mp4",
                                "-o", os.path.join(out, "%(uploader_id,uploader|video)s %(id)s.%(ext)s"), link], capture_output=True, text=True)
            print(("ok   " if r.returncode == 0 else "FAIL ") + link + ("" if r.returncode == 0 else "  " + r.stderr.strip().splitlines()[-1][:200]))
        print(json.dumps(files(box, "inspiration videos"), indent=1))
    elif cmd == "new":
        name = " ".join(a[1:]).strip() or "video"
        dst = os.path.join(os.path.dirname(box), name)
        for sub, to in (("inspiration videos", "inspiration"), ("my raw video", "raw")):
            os.makedirs(os.path.join(dst, to), exist_ok=True)
            for f in files(box, sub):
                shutil.move(f, os.path.join(dst, to, os.path.basename(f)))
        print(dst)
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
