"""update.py -- GET THE NEWEST EDITING ENGINE (run: ee update). Your settings, models, videos and installed tools stay.
`ee update --check` only says whether a newer version is on GitHub (once a day) and what is new; it changes nothing.
A git copy: `git pull`. A downloaded copy: the newest code comes as a zip from GitHub and replaces the code files only
(never .venv, .tools, models, .local, node_modules, skill/ENGINE_PATH.txt). Then the setup runs again (it skips what is done)."""
import datetime, io, json, os, re, shutil, subprocess, sys, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
REPO = os.environ.get("EDITING_ENGINE_REPO", "KallawayContent/editing-engine")
KEEP = {".venv", ".tools", "models", ".local", "node_modules", ".git", "ENGINE_PATH.txt"}


RAW = f"https://raw.githubusercontent.com/{REPO}/main/"


def vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")) or (0,)


def fetch(name):
    """A file of the newest version on GitHub, as text (urllib, then curl as a fallback)."""
    try:
        req = urllib.request.Request(RAW + name, headers={"User-Agent": "editing-engine-update"})
        return urllib.request.urlopen(req, timeout=8).read().decode("utf-8")
    except Exception:
        curl = shutil.which("curl") or shutil.which("curl.exe")
        if not curl:
            raise
        return subprocess.run([curl, "-fsSL", "--max-time", "8", RAW + name], capture_output=True, text=True, check=True,
                              encoding="utf-8").stdout


def check():
    """ee update --check [--force]: is a newer version on GitHub? At most one network check a day (cached in .local)."""
    local = open(os.path.join(ROOT, "VERSION"), encoding="utf-8").read().strip() if os.path.exists(os.path.join(ROOT, "VERSION")) else ""
    cache = os.path.join(ROOT, ".local", "update_check.json")
    today = datetime.date.today().isoformat()
    c = {}
    if os.path.exists(cache) and "--force" not in sys.argv:
        try:
            c = json.load(open(cache, encoding="utf-8"))
        except ValueError:
            c = {}
    if c.get("date") != today:
        try:
            c = dict(date=today, latest=fetch("VERSION").strip(), changes=fetch("CHANGES.md"))
        except Exception:
            print("could not check for a new version (no internet connection?)"); return 0
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        json.dump(c, open(cache, "w", encoding="utf-8"))
    latest = c.get("latest", "")
    if vtuple(latest) <= vtuple(local):
        print(f"up to date ({local or 'unknown'})"); return 0
    print(f"NEW VERSION: {latest} (this computer has {local or 'an older version'}). Install it with: ee update")
    new = [b for b in c.get("changes", "").split("\n## ")[1:] if vtuple(b.split("\n")[0]) > vtuple(local)]
    for b in new[:5]:
        print("## " + b.strip())
    return 0


def main():
    if "--check" in sys.argv:
        sys.exit(check())
    if os.path.isdir(os.path.join(ROOT, ".git")) and shutil.which("git"):
        subprocess.run(["git", "-C", ROOT, "pull", "--ff-only"], check=True)
    else:
        url = f"https://codeload.github.com/{REPO}/zip/refs/heads/main"
        print("downloading", url)
        data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "editing-engine-update"}), timeout=120).read()
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            top = zf.namelist()[0].split("/")[0]
            for n in zf.namelist():
                rel = n[len(top) + 1:]
                if not rel or n.endswith("/") or any(part in KEEP for part in rel.split("/")):
                    continue
                dst = os.path.join(ROOT, *rel.split("/")); os.makedirs(os.path.dirname(dst), exist_ok=True)
                with zf.open(n) as s, open(dst, "wb") as d:
                    shutil.copyfileobj(s, d)
        print("code updated")
    rc = subprocess.run([sys.executable, os.path.join(HERE, "setup.py")] + sys.argv[1:]).returncode
    c = os.path.join(ROOT, ".local", "update_check.json")
    if os.path.exists(c):
        os.remove(c)  # the next check asks GitHub again
    sys.exit(rc)


if __name__ == "__main__":
    main()
