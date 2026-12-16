"""clip_picks.py --root DIR "NAME" "PART|TERM" ["PART|TERM" ...] [--keep N] [--keep-img N] [--more] [--filter-only]
THE CLIP PICKS FOLDERS: the user picks the B-roll, not the agent. For each search term, a folder of Pinterest videos + pictures (logged out,
muted) with an empty YES folder inside; the user drags what they like into YES, and the edit uses ONLY the files in YES folders.

FOLDERS (under --root, usually <the delivery folder>/Clip picks):
  "1/1v1 TERM", "1/1v2 TERM" ... = options for the hook (part 1). "4/4v1 TERM" = options for line 4 of the script (a moment inside it in
  brackets: "4@12 s|TERM" -> "4v1 TERM (12 s)"). Call it with "hook|TERM" or "4|TERM".
  Each option folder has its own YES folder. Files: "v012_<pin>.mp4" a video, "i003_<pin>.jpg" a picture, in Pinterest's order.
WHAT COMES OUT before the user sees it (files the user would reject anyway; they go to <root>/_filtered/, never deleted here):
  - text on it (the engine's text reader): 2+ words, or 1 word on a mostly plain background (a text card), or a near-blank frame;
  - a video with 2+ cuts in its first 8 s, a video under 2 s or under 480 px; a picture under 500 px; the same pin twice.
At most N videos (--keep, default 25) and N + 10 pictures (--keep-img; --videos-only = no pictures). Three terms at a time.
--more: add to folders that exist. --filter-only: run the text filter again on the folders that exist (never on YES).
SEARCH TERMS: short (2-3 words), from the creator's own line and its idea ("content creator aesthetic"), not from the inspiration video's
own B-roll (unless the user asks for that look).
THE USER'S AESTHETIC (automatic): when config.json has "aesthetic_file" (the style file of the aesthetic builder, my-style-build-out.md) or
--aesthetic FILE is given, every term is searched IN THAT LOOK: "<term> <the user's top kept style>" ("dna helix dark cinematic";
--styles 2 = one search for each of the top 2 styles). A very specific subject that is unlikely to exist in the look (the exact company,
product, person or event of a news story) is written "plain:TERM" and searched without it. AND a styled search that brings back fewer than
--fallback videos (default 8) is searched again WITHOUT the look into the same folder, so a rare subject never comes back empty.
--no-aesthetic: plain searches for this run.
WHEN PINTEREST BLOCKS (engine/broll/stock.py, the user's own free keys: `ee keys pixabay`, `ee keys apify`): videos come from Apify (Pinterest
through Apify's servers), else Pixabay; and a folder still under 8 videos is filled from Pixabay. Each prints a "FALLBACK:" line: tell the
user when a fallback source is in use. No keys = the old way (wait for Pinterest). EE_NO_PINTEREST=1 = skip Pinterest (a test). --dry-run: print the searches it would run (one "PART|TERM" a line) and stop.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); import paths  # noqa: E402,F401  (ffmpeg on the PATH)
sys.path.insert(0, HERE)
import pinterest  # noqa: E402
import stock  # noqa: E402

OCR_PY = os.path.join(paths.ENGINE, "ocr", "visionscan.py")
IMG = (".jpg", ".jpeg", ".png", ".webp")
VID = (".mp4", ".mov", ".webm", ".gif")

args = sys.argv[1:]
if "--root" not in args:
    sys.exit("clip_picks.py needs --root DIR (the delivery folder's Clip picks)")
ROOT = os.path.expanduser(args[args.index("--root") + 1]); del args[args.index("--root"):args.index("--root") + 2]


def opt(k, d):
    if k in args:
        i = args.index(k); v = int(args[i + 1]); del args[i:i + 2]; return v
    return d


KEEP = opt("--keep", 25)
KEEP_IMG = opt("--keep-img", KEEP + 10)
if "--videos-only" in args:   # no picture searches (a style whose videos have almost no still pictures)
    args.remove("--videos-only"); KEEP_IMG = 0
NSTY = opt("--styles", 1)
FALLBACK = opt("--fallback", 8)
AESTH = None
if "--aesthetic" in args:
    i = args.index("--aesthetic"); AESTH = os.path.expanduser(args[i + 1]); del args[i:i + 2]
NO_AESTH = "--no-aesthetic" in args
MORE, ONLY, DRY = "--more" in args, "--filter-only" in args, "--dry-run" in args
args = [a for a in args if a not in ("--more", "--filter-only", "--no-aesthetic", "--dry-run")]
if not AESTH and not NO_AESTH:
    AESTH = (paths.config() or {}).get("aesthetic_file") or None
if AESTH and not os.path.isfile(os.path.expanduser(AESTH)):
    print(f"aesthetic file not found ({AESTH}): plain searches", flush=True); AESTH = None


def pack_styles(path):
    """the kept styles of the aesthetic builder's style file, the biggest share first ("### 2. Dark Cinematic (56 % of my keeps ...")"""
    with open(os.path.expanduser(path), encoding="utf-8") as f:
        t = f.read()
    got = [(m.group(1).strip(), int(m.group(2))) for m in re.finditer(r"^#{2,4}\s*\d+\.\s*(.+?)\s*\((\d+)\s*%", t, re.M)]
    return [n for n, pc in sorted(got, key=lambda x: -x[1])]
if len(args) < 1 or (len(args) < 2 and not ONLY):
    sys.exit(__doc__)
name, pairs = args[0], [a.split("|", 1) if "|" in a else ["", a] for a in args[1:]]
PLAIN = {}   # a styled term -> its plain term (the fallback search)
if AESTH:
    STY = [x.lower() for x in pack_styles(AESTH)[:NSTY]]
    if STY:
        print("aesthetic:", AESTH, "->", ", ".join(STY), flush=True)
        styled = []
        for pt, tm in pairs:
            if tm.startswith("plain:"):
                styled.append([pt, tm[6:]]); continue
            for st in STY:
                styled.append([pt, f"{tm} {st}"]); PLAIN[f"{tm} {st}"] = tm
        pairs = styled
    else:
        print(f"aesthetic: no kept styles found in {AESTH}: plain searches", flush=True)
else:
    pairs = [[pt, tm[6:] if tm.startswith("plain:") else tm] for pt, tm in pairs]
if DRY:
    for pt, tm in pairs:
        print(f"SEARCH {pt or 'hook'}|{tm}" + (f"   (thin -> also plain \"{PLAIN[tm]}\")" if tm in PLAIN else ""))
    sys.exit(0)
root = ROOT; os.makedirs(root, exist_ok=True)
FILT = os.path.join(root, "_filtered"); os.makedirs(FILT, exist_ok=True)
POOL = os.path.join(root, "_downloads"); os.makedirs(POOL, exist_ok=True)
with open(os.path.join(root, "HOW TO PICK.txt"), "w", encoding="utf-8") as f:
    f.write("Folder \"1\" = the hook (line 1): \"1v1 ...\", \"1v2 ...\" are options for it; folder \"4\" = line 4 of the video: \"4v1 ...\" ...\n"
            "Open a folder and look through the clips (Mac: select the first one and press the space bar, then the arrow keys).\n"
            "Drag every clip you like into that folder's own YES folder. ONLY the clips in YES folders are used; a folder with an empty YES is not used.\n"
            "Your own clips can go into a YES folder too. The opening needs about 4-6 clips in all; a later part 1-3.\n"
            "Then tell the agent: \"I picked my clips\".\n")


def pin_id(fn):
    m = re.search(r"(?:pinterest|pixabay|apify)_(.+?)\.(mp4|mov|gif|webm|jpe?g|png|webp)$", fn, re.I)
    return (m.group(1) if m else re.sub(r"^[vi]\d+_", "", os.path.splitext(fn)[0]))[:40]


def probe(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration", "-of", "json", p],
                       capture_output=True, text=True)
    try:
        j = json.loads(r.stdout); s = j["streams"][0]
        return s.get("width") or 0, s.get("height") or 0, float(j.get("format", {}).get("duration") or 0)
    except Exception:
        return 0, 0, 0


def cuts(p):
    r = subprocess.run(["ffmpeg", "-v", "info", "-t", "8", "-i", p, "-an", "-vf", "select='gt(scene,0.32)',metadata=print", "-f", "null", "-"],
                       capture_output=True, text=True)
    return r.stderr.count("lavfi.scene_score")


def flat_share(img):
    """the share of the picture near its main colour (a text card or a blank slide is mostly one colour)"""
    try:
        import numpy as np
        from PIL import Image
        a = np.asarray(Image.open(img).convert("RGB").resize((128, 128))).astype(float)
        return float((np.abs(a - np.median(a.reshape(-1, 3), axis=0)).sum(axis=2) < 30).mean())
    except Exception:
        return 0.0


def has_text(p):
    """words on the picture or on a video frame (0.8 / 2.5 / 4.5 s)"""
    with tempfile.TemporaryDirectory() as td:
        fs = [p]
        if not p.lower().endswith(IMG):
            fs = []
            for k, t in enumerate((0.8, 2.5, 4.5)):
                f = os.path.join(td, f"{k}.png")
                subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", p, "-frames:v", "1", f])
                if os.path.exists(f):
                    fs.append(f)
        else:
            f = os.path.join(td, "i.png")
            subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-frames:v", "1", f])
            fs = [f] if os.path.exists(f) else []
        if not fs:
            return False
        flats = [flat_share(f) for f in fs]
        r = subprocess.run([sys.executable, OCR_PY, "--no-faces"] + fs, capture_output=True, text=True)
    for k, line in enumerate(r.stdout.splitlines()):
        try:
            t = [x for x in json.loads(line).get("text", []) if x["conf"] >= 0.5 and re.search(r"[A-Za-z]{3,}", x["s"])]
        except Exception:
            continue
        words = sum(len(re.findall(r"[A-Za-z]{2,}", x["s"])) for x in t); fl = flats[k] if k < len(flats) else 0.0
        if words >= 2 or (words >= 1 and fl >= 0.6) or fl >= 0.85:
            return True
    return False


def ok_file(p, kind):
    w, h, d = probe(p)
    if kind == "video" and (min(w, h) < 480 or d < 2.0):
        return "small or short"
    if kind == "image" and min(w, h) < 500:
        return "small"
    if kind == "video" and cuts(p) >= 2:
        return "cuts"
    if has_text(p):
        return "text"
    return ""


FOLD = re.compile(r"^(?:WINNER )?(\d+)v(\d+) (.+?)( \([^)]*\))?$")


def scan():
    out = []
    for d in sorted(os.listdir(root)):
        p = os.path.join(root, d)
        if os.path.isdir(p) and d.isdigit():
            out += [(e, os.path.join(p, e)) for e in sorted(os.listdir(p)) if FOLD.match(e) and os.path.isdir(os.path.join(p, e))]
    return out


existing = scan()
if ONLY:
    for d, sub in existing:
        out = 0
        for fn in sorted(os.listdir(sub)):
            p = os.path.join(sub, fn)
            if os.path.isfile(p) and fn.lower().endswith(IMG + VID) and has_text(p):
                os.replace(p, os.path.join(FILT, fn)); out += 1
        print(f"[{name}] {d}: {out} with text on them moved out", flush=True)
    sys.exit(0)

seen = {pin_id(f) for d, sp in existing for dp, dn, fn in os.walk(sp) for f in fn}
jobs = []
for part, term in pairs:
    part = part or "hook"; at = ""
    if "@" in part:
        part, at = part.split("@", 1)
    pre = "1v" if part.startswith("hook") else f"{int(re.sub(r'[^0-9]', '', part) or 1)}v"
    mine = [(int(FOLD.match(d).group(2)), d, sp) for d, sp in existing if re.sub(r"^WINNER ", "", d).startswith(pre)]
    old = [(d, sp) for n, d, sp in mine if FOLD.match(d).group(3) == term]
    if old and not MORE:
        print("done before:", old[0][0]); continue
    label = old[0][0] if old else f"{pre}{max([n for n, d, sp in mine] or [0]) + 1} {term}" + (f" ({at})" if at else "")
    sub = old[0][1] if old else os.path.join(root, pre[:-1], label); existing.append((label, sub))
    os.makedirs(os.path.join(sub, "YES"), exist_ok=True); jobs.append((label, term, sub))


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40]


BLOCKED = [1] if os.environ.get("EE_NO_PINTEREST") else []   # once Pinterest blocks, the rest of the run goes to the fallback


def run(job):
    label, term, sub = job
    got = {}
    for kind, pre, keep in (("video", "v", KEEP), ("image", "i", KEEP_IMG)):
        have = sum(1 for f in os.listdir(sub) if f.startswith(pre))
        if have >= keep:
            continue
        folder = os.path.join(POOL, slug(term) + ("-videos" if kind == "video" else ""))
        n = int((keep - have) * 2.5); fb = stock.key("apify_token") or stock.key("pixabay_key")
        if not BLOCKED:
            try:
                got[kind] = (folder, pinterest.get(term, folder, n, videos=(kind == "video"), seen=set(seen), on_block="raise" if fb else "wait"))
                continue
            except pinterest.Blocked:
                BLOCKED.append(1)
        # Pinterest blocks this connection: videos come from Apify (Pinterest through Apify's servers), else Pixabay; pictures wait
        if kind == "video" and fb:
            print(f"FALLBACK: Pinterest blocked -> \"{term}\" from " + ("Apify" if stock.key("apify_token") else "Pixabay"), flush=True)
            got[kind] = (folder, stock.apify(term, folder, n, seen) or stock.pixabay(term, folder, n, seen))
    return job, got


def take(label, sub, got):
    why = {}
    for kind, pre, keep in (("video", "v", KEEP), ("image", "i", KEEP_IMG)):
        if kind not in got:
            continue
        have = sum(1 for f in os.listdir(sub) if f.startswith(pre) and os.path.isfile(os.path.join(sub, f)))
        for p in got[kind][1]:
            fn = os.path.basename(p); pid = pin_id(fn)
            if not os.path.isfile(p):
                continue
            if pid in seen or have >= keep:
                continue
            bad = ok_file(p, kind)
            if bad:
                why[bad] = why.get(bad, 0) + 1; os.replace(p, os.path.join(FILT, fn)); continue
            seen.add(pid); have += 1
            os.replace(p, os.path.join(sub, pre + fn.split("_")[0] + "_" + pid + os.path.splitext(fn)[1].lower()))
    return why


def count(sub):
    return (sum(1 for f in os.listdir(sub) if f.startswith("v") and os.path.isfile(os.path.join(sub, f))),
            sum(1 for f in os.listdir(sub) if f.startswith("i") and os.path.isfile(os.path.join(sub, f))))


thin = []
for (label, term, sub), got in ThreadPoolExecutor(3).map(run, jobs):
    why = take(label, sub, got); nv, ni = count(sub)
    print(f"[{name}] {label}: {nv} videos + {ni} pictures; filtered out: " + (", ".join(f"{v} {k}" for k, v in sorted(why.items())) or "none"), flush=True)
    if term in PLAIN and nv < FALLBACK:
        thin.append((label, PLAIN[term], sub))
# a rare subject in the look came back thin: search it again WITHOUT the look, into the same folder
for (label, term, sub), got in ThreadPoolExecutor(3).map(run, thin):
    why = take(label, sub, got); nv, ni = count(sub)
    print(f"[{name}] {label} + plain \"{term}\" (few in the look): {nv} videos + {ni} pictures", flush=True)
# THE LAST FILL: a folder still under 8 videos gets Pixabay videos (the term, then the term without the look), so none comes back empty
if stock.key("pixabay_key"):
    for label, term, sub in jobs:
        nv, ni = count(sub)
        if nv >= min(8, KEEP):
            continue
        print(f"FALLBACK: {label} has {nv} videos -> Pixabay", flush=True)
        folder = os.path.join(POOL, "pixabay-" + slug(term)); fs = stock.pixabay(term, folder, 20, seen)
        if term in PLAIN:
            fs += stock.pixabay(PLAIN[term], folder, 20, seen)
        take(label, sub, {"video": (folder, fs)}); nv, ni = count(sub)
        print(f"[{name}] {label} + Pixabay: {nv} videos + {ni} pictures", flush=True)
print("READY:", root)
