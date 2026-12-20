#!/bin/sh
# install.sh -- installs Editing Engine on a Mac (Apple Silicon). Paste this ONE line into Terminal:
#   curl -fsSL https://raw.githubusercontent.com/KallawayContent/editing-engine/main/install.sh | sh
# The folder: ~/editing-engine. It downloads the code (no git needed), then runs setup/setup.sh.
# Env (optional): EDITING_ENGINE_HOME = another folder; EDITING_ENGINE_REF = a branch, tag or commit (the tests pin one).
set -e
REPO="${EDITING_ENGINE_REPO:-KallawayContent/editing-engine}"
REF="${EDITING_ENGINE_REF:-main}"
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*)
    echo "[install] Windows (Git Bash): running the Windows install"
    exec powershell.exe -NoProfile -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/$REPO/$REF/install.ps1 | iex" ;;
  Darwin) ;;
  *) echo "Editing Engine runs on a Mac with Apple Silicon or on a Windows 10/11 PC. This system ($(uname -s)) is not supported."; exit 1 ;;
esac
if [ "$(uname -m)" != "arm64" ] && [ "$(sysctl -n sysctl.proc_translated 2>/dev/null)" != "1" ]; then
  echo "Editing Engine needs a Mac with Apple Silicon (M1 or newer). This Mac has an Intel processor, so Editing Engine cannot run on it."; exit 1
fi
DIR="${EDITING_ENGINE_HOME:-$HOME/editing-engine}"
if [ -f "$DIR/ee.py" ]; then
  echo "[install] Editing Engine is already in $DIR: updating it"
  exec "$DIR/ee" update
fi
echo "[install] downloading Editing Engine ($REF) into $DIR"
mkdir -p "$DIR"
curl -fsSL "https://codeload.github.com/$REPO/tar.gz/$REF" | tar -xz --strip-components=1 -C "$DIR"
echo "[install] running the setup (it downloads about 5 GB and takes 10-30 minutes)"
sh "$DIR/setup/setup.sh" || { echo "The setup stopped. Paste the same line again: it goes on where it stopped."; exit 1; }
echo ""
echo "Editing Engine is installed in $DIR"
echo "Start a NEW Claude Code or Codex session and say: edit my video"
