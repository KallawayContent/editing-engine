"""update.py -- GET THE NEWEST EDITING ENGINE (run: ee update). Your settings, models, videos and installed tools stay.
`ee update --check` only says whether a newer version is on GitHub (once a day) and what is new; it changes nothing.
A git copy: `git pull`. A downloaded copy: the newest code comes as a zip from GitHub and replaces the code files only
(never .venv, .tools, models, .local, node_modules, skill/ENGINE_PATH.txt), keeps the exec bits and removes the code files the new
version no longer has. Then the setup runs again (it skips what is done)."""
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


CODE_DIRS = ("engine", "setup", "docs", "skill", "templates", "tests", "assets", "release", ".github")
CODE_EXT = (".py", ".md", ".cmd", ".ps1", ".sh", ".txt", ".json", ".yml", ".ts", ".tsx")
SKIP = KEEP | {"__pycache__", "out", "renders"}
MANIFEST = os.path.join(ROOT, ".local", "code_files.json")


def old_code_files():
    """The code files of the version on this computer: the list the last update wrote, else every file in the code folders."""
    if os.path.exists(MANIFEST):
        try:
            return set(json.load(open(MANIFEST, encoding="utf-8")))
        except ValueError:
            pass
    out = set()
    for top in CODE_DIRS:
        for d, dirs, files in os.walk(os.path.join(ROOT, top)):
            dirs[:] = [x for x in dirs if x not in SKIP]
            out.update(os.path.relpath(os.path.join(d, f), ROOT).replace(os.sep, "/") for f in files if f not in SKIP)
    out.update(f for f in os.listdir(ROOT) if os.path.isfile(os.path.join(ROOT, f)) and (f.endswith(CODE_EXT) or f in ("ee", "VERSION", "LICENSE")))
    return out


def unpack(data):
    """The new code over the old: files written (an exec bit kept), files the new version no longer has removed.
    Windows: ee.cmd may be the file that runs this update (cmd.exe reads a batch file while it runs), so a new ee.cmd is written
    as ee.cmd.new and swapped in by a separate process 3 s after this update ends."""
    before = old_code_files()
    now, swap = set(), None
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        top = zf.namelist()[0].split("/")[0]
        for info in zf.infolist():
            rel = info.filename[len(top) + 1:]
            if not rel or info.filename.endswith("/") or any(part in KEEP for part in rel.split("/")):
                continue
            now.add(rel)
            dst = os.path.join(ROOT, *rel.split("/")); os.makedirs(os.path.dirname(dst), exist_ok=True)
            body = zf.read(info)
            if os.name == "nt" and rel == "ee.cmd":
                if not os.path.exists(dst) or open(dst, "rb").read() != body:
                    swap = dst + ".new"; open(swap, "wb").write(body)
                continue
            with open(dst, "wb") as d:
                d.write(body)
            mode = (info.external_attr >> 16) & 0o777
            if os.name != "nt" and (mode & 0o111 or rel in ("ee", "install.sh") or rel.endswith(".sh")):
                os.chmod(dst, 0o755)
    gone = sorted(before - now)
    for rel in gone:
        p = os.path.join(ROOT, *rel.split("/"))
        if os.path.isfile(p):
            os.remove(p)
    os.makedirs(os.path.dirname(MANIFEST), exist_ok=True)
    json.dump(sorted(now), open(MANIFEST, "w", encoding="utf-8"), indent=0)
    print(f"code updated ({len(now)} files" + (f"; {len(gone)} old files removed" if gone else "") + ")")
    return swap


def swap_later(new):
    """Windows: move ee.cmd.new over ee.cmd after this process and the ee.cmd that started it have ended."""
    cur = new[:-4]
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(f'cmd /c ping -n 4 127.0.0.1 >nul & move /y "{new}" "{cur}" >nul', creationflags=flags, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    if "--check" in sys.argv:
        sys.exit(check())
    swap = None
    if os.path.isdir(os.path.join(ROOT, ".git")) and shutil.which("git"):
        subprocess.run(["git", "-C", ROOT, "pull", "--ff-only"], check=True)
    else:
        url = os.environ.get("EDITING_ENGINE_ZIP_URL") or f"https://codeload.github.com/{REPO}/zip/refs/heads/main"   # the env: tests
        print("downloading", url)
        data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "editing-engine-update"}), timeout=120).read()
        swap = unpack(data)
    rc = subprocess.run([sys.executable, os.path.join(HERE, "setup.py")] + [x for x in sys.argv[1:] if x != "--force"]).returncode
    c = os.path.join(ROOT, ".local", "update_check.json")
    if os.path.exists(c):
        os.remove(c)  # the next check asks GitHub again
    if swap:
        swap_later(swap)
    sys.exit(rc)


if __name__ == "__main__":
    main()
