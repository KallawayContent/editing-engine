"""check_private.py -- the release gate: no private names, paths or project history in the public package.
Run it before every commit:  python release/check_private.py   (exit 1 = a hit; fix it or add a reasoned line to release/allow.txt).
It reads every text file of the repo (not .git, .venv, models, node_modules, .local, .tools)."""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORDS = [r"\bsam\b(?![ -]?2)", r"samuel", r"samgritton", r"samuelcodinggod", r"cheyenne", r"marlie", r"girl ?boss", r"\bkyle\b", r"cammie", r"\bkami\b",
         r"~/main\b", r"/users/[a-z]", r"c:\\\\users\\\\[a-z]", r"\balison\b", r"\bvarun\b", r"\bnick'?s?\b", r"\bzoe\b", r"vortex", r"bethany",
         r"bootzy", r"intentions app", r"flash goated", r"epidemic", r"pixabay", r"thailand", r"\btest 0?\d\d?\b", r"\bc1232\b",
         r"helvetica now", r"pink (girl )?style", r"\bher face\b", r"\bshe says\b", r"ai editing system", r"capcut codex"]
SKIP_DIRS = {".git", ".venv", "models", "node_modules", ".local", ".tools", "__pycache__", "out", "build"}
TEXT = {".py", ".md", ".json", ".txt", ".sh", ".ps1", ".cmd", ".ts", ".tsx", ".yml", ".yaml", ".swift", ".toml", ".cfg", ""}
allow = set()
af = os.path.join(ROOT, "release", "allow.txt")
if os.path.exists(af):
    for line in open(af, encoding="utf-8"):
        line = line.split("#")[0].strip()
        if line:
            allow.add(line)
rx = re.compile("|".join(WORDS), re.I)
hits = 0


def candidates():
    """The files git would commit (tracked + new, not ignored); without git, every file outside SKIP_DIRS."""
    import subprocess
    try:
        out = subprocess.run(["git", "-C", ROOT, "ls-files", "-co", "--exclude-standard"], capture_output=True, text=True, check=True).stdout
        for rel in out.splitlines():
            yield os.path.join(ROOT, *rel.split("/")), rel
        return
    except Exception:
        pass
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for fn in files:
            p = os.path.join(d, fn); yield p, os.path.relpath(p, ROOT).replace(os.sep, "/")


for p, rel in candidates():
        fn = os.path.basename(p)
        if os.path.splitext(fn)[1].lower() not in TEXT or rel in ("release/check_private.py", "release/allow.txt"):
            continue
        try:
            lines = open(p, encoding="utf-8").read().splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        for i, line in enumerate(lines, 1):
            for m in rx.finditer(line):
                if f"{rel}:{m.group(0).lower()}" in allow or m.group(0).lower() in allow:
                    continue
                hits += 1
                print(f"{rel}:{i}: [{m.group(0)}] {line.strip()[:150]}")
print(f"== {hits} private hits")
sys.exit(1 if hits else 0)
