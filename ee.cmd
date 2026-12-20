@echo off
rem ee.cmd -- run an Editing Engine tool with the Editing Engine Python (Windows). "ee list" shows the tools.
rem In Git Bash, use the "ee" file next to this one: cmd.exe cuts a link with "&" in it.
if not exist "%~dp0.venv\Scripts\python.exe" (
  echo Editing Engine is not set up yet: run  powershell -ExecutionPolicy Bypass -File "%~dp0setup\setup.ps1"
  exit /b 2
)
rem The last line: cmd.exe then returns the exit code of the tool. "ee update" swaps in a new ee.cmd after this one ends.
"%~dp0.venv\Scripts\python.exe" "%~dp0ee.py" %*
