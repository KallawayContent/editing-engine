# Editing Engine: instructions for an AI agent (Claude Code, Codex, or another agent with a shell)

The user wants Editing Engine installed, or wants to use it. Follow this file exactly.

**It needs Claude Code or Codex on the user's computer.** The ChatGPT and Claude chat apps cannot install it: they have no shell on the
user's computer. If you are a chat app, tell the user this in one sentence and stop.

## Using it (already installed)

Read `skill/SKILL.md` and do what it says. (When the setup has run, the same skill is also linked into `~/.claude/skills/editing-engine`
for Claude Code and `~/.agents/skills/editing-engine` for Codex.)

## Installing it

What the computer needs: a Mac with Apple Silicon (M1 or newer) and macOS 14 or newer, OR a Windows 10/11 64-bit PC (an ARM PC with a
Snapdragon processor works too, more slowly: it runs the x64 programs by Windows' emulation); about 12 GB of free disk space; an internet
connection. No admin password, no git, no Python, no Node.js needed: the setup brings its own copies into the Editing Engine folder.
An Intel Mac and Linux are not supported: the setup says so in one sentence and stops.

**Codex users:** the setup downloads about 5 GB from the internet (Python packages, ffmpeg, Node.js, the AI models). Codex blocks network
access by default: approve the network access when Codex asks, or start Codex with network access allowed, before you run the line below.

1. **Run the ONE install line.** It picks the folder, downloads the code (no git needed), runs the setup, and checks it. It takes 10-30
   minutes. Run it as a BACKGROUND command (or with the longest timeout your shell tool allows) and wait for it to end. It is safe to run
   again: when it stops early (a timeout, a network error), run the same line again; it goes on where it stopped. On a computer that has
   Editing Engine already, the same line updates it.
   - **Mac** (Terminal, bash or zsh):
     ```
     curl -fsSL https://raw.githubusercontent.com/KallawayContent/editing-engine/main/install.sh | sh
     ```
   - **Windows** (the same line works in PowerShell, in Command Prompt and in Git Bash, the shell that Claude Code uses on Windows):
     ```
     powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/KallawayContent/editing-engine/main/install.ps1 | iex"
     ```
   The folder: `~/editing-engine` on a Mac; `%USERPROFILE%\editing-engine` on Windows, or `C:\editing-engine` when the Windows user name
   has letters outside A-Z (for example "Renée"), because some AI libraries cannot open such folders. The last lines name the folder.
2. **Check it** (the install line already ran this check; run it again after a problem). Every required line must say `ok`. A `MISSING`
   line names its fix; usually: run the install line again.
   - Mac: `~/editing-engine/ee doctor`
   - Windows PowerShell: `& "$env:USERPROFILE\editing-engine\ee.cmd" doctor`
   - Windows Command Prompt: `"%USERPROFILE%\editing-engine\ee.cmd" doctor`
   - Windows Git Bash: `~/editing-engine/ee doctor` (the `ee` file, not `ee.cmd`: it passes links with `&` in them correctly)
   (With the `C:\editing-engine` folder, use that folder in these commands.)
3. **Tell the user** (in plain words): your editing engine is installed. Start a NEW agent session (so the `editing-engine` skill loads) and say
   "edit my video": the agent then opens a folder and shows where to drag the inspiration videos and the raw video. (Or say it all at
   once: "Edit my video raw.mp4 in the style of these inspiration videos: a.mp4, b.mp4".)

Do not install anything outside the Editing Engine folder except the two skill links. Do not change the user's PATH or shell profile.
If a step fails, show the user the last lines of the error and the step number; do not invent a workaround that installs system software.

The parts, by hand (only when the install line cannot run): download https://codeload.github.com/KallawayContent/editing-engine/zip/refs/heads/main,
unpack it into the folder, then run `sh <folder>/setup/setup.sh` (Mac or Git Bash) or
`powershell -ExecutionPolicy Bypass -File "<folder>\setup\setup.ps1"` (Windows).

## Working on Editing Engine itself (for developers)

- `ee.py` = the one command; `engine/` = the tools (each one has its full help at the top of its file); `setup/` = install + doctor +
  update; `templates/remotion/` = the starter video project; `docs/` = the method; `skill/` = the agent skill; `tests/smoke.py` = the
  end-to-end test (`ee tests/smoke.py`, on the committed clip `tests/fixtures/raw_clip.mp4`), run by `.github/workflows/test.yml`: the one-line
  install pinned to the commit, then an edit job, on a Mac, a Mac with no Node.js, Windows (PowerShell, Command Prompt, Git Bash), a Windows
  user folder with "é" and a space, and Windows on ARM. Re-run it: `gh workflow run test.yml -R KallawayContent/editing-engine`.
- Every tool imports `engine/paths.py` first (the folders, the device, the settings). Paths in code are never absolute.
- Before a commit: `python release/check_private.py` must print `== 0 private hits`.
- Before a push that users should get: raise `VERSION` (YYYY.MM.DD; a second release on the same day = YYYY.MM.DD.2) and add its
  plain-word lines at the top of `CHANGES.md`. `ee update --check` compares the user's `VERSION` with GitHub's and shows the new lines.
