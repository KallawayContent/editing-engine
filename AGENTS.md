# Engine Edit: instructions for an AI agent (Claude Code, Codex, or another agent with a shell)

The user wants Engine Edit installed, or wants to use it. Follow this file exactly.

## Using it (already installed)

Read `skill/SKILL.md` and do what it says. (When the setup has run, the same skill is also linked into `~/.claude/skills/engine-edit`
and `~/.codex/skills/engine-edit`.)

## Installing it

What the computer needs: a Mac with Apple Silicon (M1 or newer) and macOS 14 or newer, OR a Windows 10/11 64-bit PC; about 12 GB of free
disk space; an internet connection. No admin password, no git, no Python, no Node.js needed: the setup brings its own copies into the
Engine Edit folder. An Intel Mac is not supported.

1. **Pick the folder**: `~/engine-edit` on a Mac, `%USERPROFILE%\engine-edit` on Windows.
   If it already holds `ee.py`, Engine Edit is installed: run `ee update` there (step 4 command with `update` instead of `doctor`) and stop.
2. **Download the code** (no git needed):
   - Mac (Terminal):
     ```
     mkdir -p ~/engine-edit && curl -fsSL https://codeload.github.com/KallawayContent/engine-edit/tar.gz/refs/heads/main | tar -xz --strip-components=1 -C ~/engine-edit
     ```
   - Windows (PowerShell; save the file first, then unpack with the tar.exe that Windows 10/11 has):
     ```
     New-Item -ItemType Directory -Force "$env:USERPROFILE\engine-edit" | Out-Null
     curl.exe -fsSL -o "$env:TEMP\engine-edit.tar.gz" https://codeload.github.com/KallawayContent/engine-edit/tar.gz/refs/heads/main
     tar -xzf "$env:TEMP\engine-edit.tar.gz" --strip-components=1 -C "$env:USERPROFILE\engine-edit"
     ```
3. **Run the setup.** It downloads about 5 GB (Python packages, ffmpeg, Node.js, the AI models) and takes 10-30 minutes. It is safe to run
   again: it skips what is done. Run it as a BACKGROUND command (or with the longest timeout your shell tool allows) and wait for it to
   end; if it stops early (a timeout, a network error), run the same command again.
   - Mac: `sh ~/engine-edit/setup/setup.sh`
   - Windows: `powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\engine-edit\setup\setup.ps1"`
4. **Check it**: Mac `~/engine-edit/ee doctor`, Windows `& "$env:USERPROFILE\engine-edit\ee.cmd" doctor`. Every required line must say
   `ok`. A `MISSING` line names its fix; usually: run the setup again.
5. **Tell the user** (in plain words): Engine Edit is installed; start a NEW agent session so the `engine-edit` skill loads; then give
   the agent one or more inspiration videos and a raw video, for example: "Edit my video raw.mp4 in the style of these inspiration
   videos: a.mp4, b.mp4". Ask once for their sound-effects folder and music folder (optional; see `skill/SKILL.md`).

Do not install anything outside the Engine Edit folder except the two skill links. Do not change the user's PATH or shell profile.
If a step fails, show the user the last lines of the error and the step number; do not invent a workaround that installs system software.

## Working on Engine Edit itself (for developers)

- `ee.py` = the one command; `engine/` = the tools (each one has its full help at the top of its file); `setup/` = install + doctor +
  update; `templates/remotion/` = the starter video project; `docs/` = the method; `skill/` = the agent skill; `tests/smoke.py` = the
  end-to-end test (`ee tests/smoke.py`), run by `.github/workflows/test.yml` on Windows and a Mac.
- Every tool imports `engine/paths.py` first (the folders, the device, the settings). Paths in code are never absolute.
- Before a commit: `python release/check_private.py` must print `== 0 private hits`.
