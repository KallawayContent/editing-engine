#!/bin/sh
# setup.sh -- the first run of Editing Engine on a Mac: uv (into .tools/bin), Python 3.12 (managed by uv, inside .tools), the .venv,
# then setup/setup.py does the rest. No admin password. Safe to run again. Arguments go on to setup.py (e.g. --no-models).
# In Git Bash on Windows it runs setup\setup.ps1 (the Windows setup) instead.
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

# 1. Is this computer supported? One plain sentence and stop, before any download.
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*)
    echo "[setup] Windows (Git Bash): running the Windows setup"
    exec powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(cygpath -w "$ROOT/setup/setup.ps1")" "$@" ;;
  Darwin) ;;
  Linux)
    echo "Editing Engine runs on a Mac with Apple Silicon or on a Windows 10/11 PC. Linux is not supported."; exit 1 ;;
  *)
    echo "Editing Engine runs on a Mac with Apple Silicon or on a Windows 10/11 PC. This system ($(uname -s)) is not supported."; exit 1 ;;
esac
if [ "$(uname -m)" != "arm64" ]; then
  if [ "$(sysctl -n sysctl.proc_translated 2>/dev/null)" = "1" ]; then
    echo "[setup] this Terminal runs in Rosetta (Intel mode): starting the setup again in Apple Silicon mode"
    exec arch -arm64 /bin/sh "$0" "$@"
  fi
  echo "Editing Engine needs a Mac with Apple Silicon (M1 or newer). This Mac has an Intel processor, so Editing Engine cannot run on it."; exit 1
fi
MACOS="$(sw_vers -productVersion 2>/dev/null || echo 0)"
if [ "${MACOS%%.*}" -lt 14 ] 2>/dev/null; then
  echo "Editing Engine needs macOS 14 (Sonoma) or newer. This Mac has macOS $MACOS: update macOS first (System Settings > General > Software Update)."; exit 1
fi

# 2. uv, Python 3.12 and the .venv, all inside the Editing Engine folder
mkdir -p "$ROOT/.tools/bin"
export UV_PYTHON_INSTALL_DIR="$ROOT/.tools/python"
export UV_CACHE_DIR="${UV_CACHE_DIR:-$ROOT/.tools/uv-cache}"
UV="$ROOT/.tools/bin/uv"
if [ ! -x "$UV" ]; then
  if command -v uv >/dev/null 2>&1; then UV="$(command -v uv)"
  else
    echo "[setup] installing uv into .tools/bin"
    curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$ROOT/.tools/bin" UV_NO_MODIFY_PATH=1 INSTALLER_NO_MODIFY_PATH=1 sh
  fi
fi
if [ ! -x "$ROOT/.venv/bin/python" ]; then
  "$UV" python install 3.12
  "$UV" venv --python 3.12 "$ROOT/.venv"
fi
[ -x "$ROOT/.tools/bin/uv" ] || ln -sf "$UV" "$ROOT/.tools/bin/uv"
chmod +x "$ROOT/ee" 2>/dev/null || true
exec "$ROOT/.venv/bin/python" "$ROOT/setup/setup.py" "$@"
