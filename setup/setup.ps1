# setup.ps1 -- the first run of Editing Engine on Windows: uv (into .tools\bin), Python 3.12 (managed by uv, inside .tools), the .venv,
# then setup\setup.py does the rest. No admin rights. Safe to run again. Run it with:
#   powershell -ExecutionPolicy Bypass -File "<editing-engine folder>\setup\setup.ps1"
# Arguments go on to setup.py (e.g. --no-models).
# A Windows PC with an ARM processor (Snapdragon): the x64 Python is installed and runs by Windows' x64 emulation,
# because torch has no Windows ARM build.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Root = Split-Path -Parent $PSScriptRoot

# 1. Is this computer supported? One plain sentence and stop, before any download.
if (-not [Environment]::Is64BitOperatingSystem) {
  Write-Host "Editing Engine needs 64-bit Windows 10 or 11. This PC has 32-bit Windows, so Editing Engine cannot run on it."; exit 1
}
if ([Environment]::OSVersion.Version.Major -lt 10) {
  Write-Host "Editing Engine needs Windows 10 or 11. Update Windows first."; exit 1
}
$Arch = ""
try { $Arch = [string][System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture } catch { }
if (-not $Arch) { $Arch = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE } }
$IsArm = $Arch -match "arm64"
$Py = "3.12"
if ($IsArm) {
  $Py = "cpython-3.12-windows-x86_64-none"
  Write-Host "[setup] an ARM PC: Editing Engine uses the x64 Python (Windows runs it by emulation; it is slower than on an x64 PC)"
}

# 2. uv, Python 3.12 and the .venv, all inside the Editing Engine folder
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
$VenvPy = "$Root\.venv\Scripts\python.exe"
if ($IsArm -and (Test-Path $VenvPy)) {
  # an older setup made an ARM Python here: torch cannot install into it, so make the x64 one
  $m = & $VenvPy -c "import platform; print(platform.machine())"
  if ($m -match "ARM") { Write-Host "[setup] replacing the ARM Python environment with an x64 one"; Remove-Item -Recurse -Force "$Root\.venv" }
}
if (-not (Test-Path $VenvPy)) {
  & $Uv python install $Py; if ($LASTEXITCODE) { throw "uv python install failed" }
  & $Uv venv --python $Py "$Root\.venv"; if ($LASTEXITCODE) { throw "uv venv failed" }
}
& $VenvPy "$Root\setup\setup.py" @args
exit $LASTEXITCODE
