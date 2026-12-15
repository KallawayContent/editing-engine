#!/bin/sh
# setup.sh -- the first run of Editing Engine on a Mac: uv (into .tools/bin), Python 3.12 (managed by uv, inside .tools), the .venv,
# then setup/setup.py does the rest. No admin password. Safe to run again. Arguments go on to setup.py (e.g. --no-models).
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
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
