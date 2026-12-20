# install.ps1 -- installs Editing Engine on a Windows PC. Paste this ONE line into PowerShell, Command Prompt or Git Bash:
#   powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/KallawayContent/editing-engine/main/install.ps1 | iex"
# The folder: %USERPROFILE%\editing-engine; when the user name has letters outside ASCII (e.g. "Renée"): C:\editing-engine,
# because some AI libraries cannot open such paths. It downloads the code (no git needed), then runs setup\setup.ps1.
# Env (optional): EDITING_ENGINE_HOME = another folder; EDITING_ENGINE_REF = a branch, tag or commit (the tests pin one).
& {
  $ErrorActionPreference = "Stop"
  $ProgressPreference = "SilentlyContinue"
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  $Repo = if ($env:EDITING_ENGINE_REPO) { $env:EDITING_ENGINE_REPO } else { "KallawayContent/editing-engine" }
  $Ref = if ($env:EDITING_ENGINE_REF) { $env:EDITING_ENGINE_REF } else { "main" }
  $Dir = $env:EDITING_ENGINE_HOME
  if (-not $Dir) {
    $Dir = Join-Path $env:USERPROFILE "editing-engine"
    if ($Dir -cnotmatch '^[\x20-\x7E]*$') {
      $Dir = Join-Path "$env:SystemDrive\" "editing-engine"
      Write-Host "[install] your user folder has letters outside A-Z: Editing Engine goes into $Dir"
    }
  }
  if (Test-Path (Join-Path $Dir "ee.py")) {
    Write-Host "[install] Editing Engine is already in $Dir : updating it"
    & (Join-Path $Dir "ee.cmd") update
    if ($LASTEXITCODE) { throw "the update failed (exit $LASTEXITCODE)" }
    return
  }
  Write-Host "[install] downloading Editing Engine ($Ref) into $Dir"
  New-Item -ItemType Directory -Force -Path $Dir | Out-Null
  $zip = Join-Path ([IO.Path]::GetTempPath()) ("editing-engine-" + [guid]::NewGuid().ToString("N") + ".zip")
  Invoke-WebRequest -UseBasicParsing -Uri "https://codeload.github.com/$Repo/zip/$Ref" -OutFile $zip
  Add-Type -AssemblyName System.IO.Compression.FileSystem
  $tmp = Join-Path ([IO.Path]::GetTempPath()) ("editing-engine-" + [guid]::NewGuid().ToString("N"))
  [IO.Compression.ZipFile]::ExtractToDirectory($zip, $tmp)
  $top = Get-ChildItem -LiteralPath $tmp -Directory | Select-Object -First 1
  Get-ChildItem -LiteralPath $top.FullName -Force | ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $Dir -Recurse -Force }
  Remove-Item -LiteralPath $zip, $tmp -Recurse -Force -ErrorAction SilentlyContinue
  Write-Host "[install] running the setup (it downloads about 5 GB and takes 10-30 minutes)"
  & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Dir "setup\setup.ps1")
  if ($LASTEXITCODE) { throw "the setup stopped (exit $LASTEXITCODE). Run the same line again: it goes on where it stopped." }
  Write-Host ""
  Write-Host "Editing Engine is installed in $Dir"
  Write-Host "Start a NEW Claude Code or Codex session and say: edit my video"
}
