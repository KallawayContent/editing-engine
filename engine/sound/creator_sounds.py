"""creator_sounds.py [info | open | install FOLDER ... | links | doc] -- THE CREATOR'S SOUND PACK (run: ee creatorsounds ...).
The sound effects the creator of Editing Engine uses, each tested in real edits and set up for its job (which event it goes on, how much it
is used, which part of the file plays). The list is assets/creator_sounds/creator_sounds.json. The FILES are not in this repository:
most come from Epidemic Sound (a paid subscription) and their licence does not allow sharing them; three are free (Pixabay).
A user who wants them downloads them with their own account, then this tool finds them and puts them first in each sound job.

  ee creatorsounds              a short summary (how many, the price, what is free) for the agent to tell the user
  ee creatorsounds open         writes the link list as a page (.local/creator_sounds.html) and opens it in the browser
  ee creatorsounds links        the same links as plain text
  ee creatorsounds install DIR  finds the downloaded files in DIR (sub-folders too; the downloaded file names can stay as they are),
                                copies them to .local/creator_sounds/, and puts them FIRST in each job of .local/sound_jobs.json
                                (the user's own sorted sounds and the starter pack stay after them). Run it again after more downloads.
  ee creatorsounds doc          (for developers) writes docs/CREATOR_SOUNDS.md from the list
A later `ee sortsounds` keeps the installed creator sounds first.
"""
import html
import json
import os
import re
import shutil
import subprocess
import sys
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); import paths  # noqa: E402

PACK = os.path.join(paths.ROOT, "assets", "creator_sounds", "creator_sounds.json")
COPY_DIR = os.path.join(paths.SOUND_LOCAL, "creator_sounds")
INSTALLED = os.path.join(paths.SOUND_LOCAL, "creator_sounds_installed.json")
JOBS_OUT = os.path.join(paths.SOUND_LOCAL, "sound_jobs.json")
AUDIO = (".wav", ".mp3", ".aif", ".aiff", ".flac", ".m4a", ".ogg")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def pack():
    with open(PACK, encoding="utf-8") as f:
        return json.load(f)


def norm(s):
    s = os.path.splitext(os.path.basename(s))[0].lower()
    s = re.sub(r"^es_", "", s)
    s = re.sub(r"\s*-\s*epidemic sound.*$", "", s)
    s = re.sub(r"\s*\(\d+\)$", "", s)
    return re.sub(r"[^a-z0-9]", "", s)


def length(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def info():
    P = pack(); S = P["sounds"]; es = P["epidemic_sound"]
    n_ep = sum(s["source"] == "epidemic" for s in S); n_free = len(S) - n_ep
    jobs = sorted({j["job"] for s in S for j in s["jobs"]})
    print(f"The creator's sound pack: {len(S)} sound effects ({n_ep} from Epidemic Sound, {n_free} free from Pixabay), "
          f"set up for {len(jobs)} sound jobs: {', '.join(jobs)}.")
    print(f"Epidemic Sound {es['plan']} plan: {es['price']}; free trial: {'yes' if es.get('free_trial') else 'no'}. {es['licence_note']}")
    print(P["not_in_the_pack"])
    if os.path.exists(INSTALLED):
        got = json.load(open(INSTALLED, encoding="utf-8"))
        print(f"Installed on this computer: {len(got['sounds'])} of {len(S)}.")
    else:
        print("Installed on this computer: none yet.")


def rows():
    P = pack()
    for src in ("epidemic", "pixabay"):
        for s in P["sounds"]:
            if s["source"] == src:
                yield src, s


def links():
    for src, s in rows():
        print(f"[{src}] {s['name']}\n    {s['url']}")


def page():
    P = pack(); es = P["epidemic_sound"]; px = P["pixabay"]
    body = []
    for src, title, how in (("epidemic", f"Epidemic Sound ({es['price']})", es["download_how"]), ("pixabay", "Free (Pixabay)", px["download_how"])):
        items = "".join(
            f"<li><label><input type=checkbox> <a href='{html.escape(s['url'])}' target=_blank>{html.escape(s['name'])}</a></label>"
            f"<span>{html.escape(', '.join(j['job'] for j in s['jobs']))}</span></li>" for g, s in rows() if g == src)
        body.append(f"<h2>{html.escape(title)}</h2><p>{html.escape(how)}</p><ol>{items}</ol>")
    doc = ("<!doctype html><meta charset=utf-8><title>The creator's sound pack</title><style>body{font:15px/1.5 system-ui,sans-serif;"
           "max-width:860px;margin:32px auto;padding:0 16px}li{margin:4px 0}span{color:#777;font-size:13px;margin-left:8px}"
           "</style><h1>The creator's sound pack</h1>"
           f"<p>{html.escape(P['epidemic_sound']['licence_note'])} When all files are downloaded, tell your agent: "
           "<b>\"I downloaded the creator's sounds into &lt;folder&gt;\"</b>.</p>" + "".join(body))
    os.makedirs(paths.LOCAL, exist_ok=True)
    out = os.path.join(paths.LOCAL, "creator_sounds.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(doc)
    return out


def install(folders):
    P = pack(); S = P["sounds"]
    files = []
    for d in folders:
        for r, _, fs in os.walk(d):
            files += [os.path.join(r, f) for f in fs if f.lower().endswith(AUDIO) and not f.startswith(".")]
    by_norm = {}
    for f in files:
        by_norm.setdefault(norm(f), []).append(f)
    os.makedirs(COPY_DIR, exist_ok=True)
    got, missing, warn = [], [], []
    for s in S:
        hit = None
        if s["source"] == "epidemic":
            hit = next((f for f in files if s["id"] in f.lower()), None)
            hit = hit or (by_norm.get(norm(s["name"])) or [None])[0]
            if not hit:
                k = norm(s["name"])
                hit = next((f for n, fl in by_norm.items() if k and k in n for f in fl), None)
        else:
            hit = next((f for f in files if re.search(rf"(^|[^0-9]){s['id']}([^0-9]|$)", os.path.basename(f))), None)
        if not hit:
            missing.append(s); continue
        L = length(hit)
        if L is not None and abs(L - s["length_s"]) > 0.25:
            warn.append(f"{os.path.basename(hit)}: {L:.2f} s, the creator's file is {s['length_s']:.2f} s (maybe another version)")
        dst = os.path.join(COPY_DIR, os.path.basename(hit))
        if os.path.abspath(hit) != os.path.abspath(dst):
            shutil.copy2(hit, dst)
        got.append(dict(s, file=dst))
    if os.path.exists(INSTALLED):   # keep the ones found in an earlier run
        old = {x["id"]: x for x in json.load(open(INSTALLED, encoding="utf-8"))["sounds"] if os.path.exists(x["file"])}
        for x in got:
            old[x["id"]] = x
        got = list(old.values())
        have = {x["id"] for x in got}
        missing = [s for s in missing if s["id"] not in have]
    with open(INSTALLED, "w", encoding="utf-8") as f:
        json.dump(dict(sounds=got), f, indent=1, ensure_ascii=False)
    if not os.path.exists(JOBS_OUT):   # no sorted library yet: start from the starter pack
        subprocess.run([sys.executable, os.path.join(HERE, "sort_library.py")], capture_output=True)
    J = json.load(open(JOBS_OUT, encoding="utf-8")) if os.path.exists(JOBS_OUT) else {"jobs": {}}
    J["jobs"] = merge(J.get("jobs", {}))
    with open(JOBS_OUT, "w", encoding="utf-8") as f:
        json.dump(J, f, indent=1, ensure_ascii=False)
    print(f"found {len(got)} of {len(S)} of the creator's sounds -> {COPY_DIR}")
    for w in warn:
        print("  check:", w)
    if missing:
        print(f"still missing ({len(missing)}): download them, then run this again")
        for s in missing:
            print(f"  - {s['name']}  {s['url']}")
    for job, lst in J["jobs"].items():
        first = [os.path.basename(x["file"]) for x in lst[:2]]
        print(f"  {job:13s} {', '.join(first) or '(nothing)'}")
    print("->", JOBS_OUT)


def merge(jobs):
    """Put the installed creator sounds first in each job (by weight), before the user's sorted sounds and the starter pack."""
    if not os.path.exists(INSTALLED):
        return jobs
    got = json.load(open(INSTALLED, encoding="utf-8"))["sounds"]
    out = {}
    names = set(jobs) | {j["job"] for s in got for j in s["jobs"]}
    for job in names:
        mine = []
        for s in got:
            for j in s["jobs"]:
                if j["job"] == job and os.path.exists(s["file"]):
                    e = dict(file=s["file"], weight=j["weight"], creator=True, name=s["name"])
                    for k in ("start_s", "end_s", "takes", "note"):
                        if k in s:
                            e[k] = s[k]
                    if j.get("for"):
                        e["for"] = j["for"]
                    mine.append(e)
        mine.sort(key=lambda e: -e["weight"])
        rest = [e for e in jobs.get(job, []) if not e.get("creator")]
        out[job] = mine + rest
    return out


def doc():
    P = pack(); es = P["epidemic_sound"]
    L = ["# The creator's sound pack", "",
         "The sound effects the creator of Editing Engine uses. Each one is tested in real edits and set up for its job.",
         "The files are not in this repository (their licences do not allow sharing). Download them with your own account,",
         "then tell your agent the folder (`ee creatorsounds install <folder>`). Optional: Editing Engine works without them.", "",
         f"- **Epidemic Sound** ({sum(s['source'] == 'epidemic' for s in P['sounds'])} sounds): {es['plan']} plan, {es['price']}. "
         f"{es['licence_note']} [Pricing]({es['pricing_url']})",
         f"- **Pixabay** ({sum(s['source'] == 'pixabay' for s in P['sounds'])} sounds): free. {P['pixabay']['licence_note']}",
         f"- {P['not_in_the_pack']}", "", "| # | Sound | Source | Jobs | Note |", "|---|---|---|---|---|"]
    for i, (src, s) in enumerate(rows(), 1):
        jobs = "; ".join(f"{j['job']} ({j['weight']})" for j in s["jobs"])
        note = "; ".join(x for x in [s.get("note", "")] + [j.get("for", "") for j in s["jobs"]] if x)
        L.append(f"| {i} | [{s['name']}]({s['url']}) | {src} | {jobs} | {note} |")
    L += ["", "Jobs: see `engine/sound/jobs.json`. The number after a job = its weight (3 = a favourite, used most)."]
    out = os.path.join(paths.ROOT, "docs", "CREATOR_SOUNDS.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("->", out)


def main(a):
    cmd = a[0] if a else "info"
    if cmd == "info":
        info()
    elif cmd == "links":
        links()
    elif cmd == "open":
        p = page(); print(p)
        if "--no-open" not in a:
            webbrowser.open("file://" + p.replace(os.sep, "/") if not paths.IS_WIN else p)
    elif cmd == "install":
        dirs = [d for d in a[1:] if not d.startswith("--")]
        if not dirs:
            raise SystemExit("ee creatorsounds install FOLDER: the folder with the downloaded sounds")
        install(dirs)
    elif cmd == "doc":
        doc()
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
