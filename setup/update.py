"""update.py -- GET THE NEWEST ENGINE EDIT (run: ee update). Your settings, models, videos and installed tools stay.
A git copy: `git pull`. A downloaded copy: the newest code comes as a zip from GitHub and replaces the code files only
(never .venv, .tools, models, .local, node_modules, skill/ENGINE_PATH.txt). Then the setup runs again (it skips what is done)."""
import io, os, shutil, subprocess, sys, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
REPO = os.environ.get("ENGINE_EDIT_REPO", "KallawayContent/engine-edit")
KEEP = {".venv", ".tools", "models", ".local", "node_modules", ".git", "ENGINE_PATH.txt"}


def main():
    if os.path.isdir(os.path.join(ROOT, ".git")) and shutil.which("git"):
        subprocess.run(["git", "-C", ROOT, "pull", "--ff-only"], check=True)
    else:
        url = f"https://codeload.github.com/{REPO}/zip/refs/heads/main"
        print("downloading", url)
        data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "engine-edit-update"}), timeout=120).read()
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
    sys.exit(subprocess.run([sys.executable, os.path.join(HERE, "setup.py")] + sys.argv[1:]).returncode)


if __name__ == "__main__":
    main()
