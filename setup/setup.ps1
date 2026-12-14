# setup.ps1 -- the first run of Engine Edit on Windows: uv (into .tools\bin), Python 3.12 (managed by uv, inside .tools), the .venv,
# then setup\setup.py does the rest. No admin rights. Safe to run again. Run it with:
#   powershell -ExecutionPolicy Bypass -File "<engine-edit folder>\setup\setup.ps1"
# Arguments go on to setup.py (e.g. --no-models).
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Root = Split-Path -Parent $PSScriptRoot
New-Item -ItemType Directory -Force -Path "$Root\.tools\bin" | Out-Null
$env:UV_PYTHON_INSTALL_DIR = "$Root\.tools\python"
if (-not $env:UV_CACHE_DIR) { $env:UV_CACHE_DIR = "$Root\.tools\uv-cache" }
$env:PYTHONUTF8 = "1"
$Uv = "$Root\.tools\bin\uv.exe"
if (-not (Test-Path $Uv)) {
  $sys = Get-Command uv -ErrorAction SilentlyContinue
  if ($sys) { Copy-Item $sys.Source $Uv }
  else {
    Write-Host "[setup] installing uv into .tools\bin"
    $env:UV_INSTALL_DIR = "$Root\.tools\bin"; $env:UV_NO_MODIFY_PATH = "1"; $env:INSTALLER_NO_MODIFY_PATH = "1"
    $script = Join-Path $env:TEMP "uv-install.ps1"
    Invoke-WebRequest -UseBasicParsing -Uri "https://astral.sh/uv/install.ps1" -OutFile $script
    & powershell -NoProfile -ExecutionPolicy Bypass -File $script
    if (-not (Test-Path $Uv)) { throw "uv did not install into $Root\.tools\bin" }
  }
}
if (-not (Test-Path "$Root\.venv\Scripts\python.exe")) {
  & $Uv python install 3.12; if ($LASTEXITCODE) { throw "uv python install failed" }
  & $Uv venv --python 3.12 "$Root\.venv"; if ($LASTEXITCODE) { throw "uv venv failed" }
}
& "$Root\.venv\Scripts\python.exe" "$Root\setup\setup.py" @args
exit $LASTEXITCODE
