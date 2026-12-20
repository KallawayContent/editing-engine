@echo off
rem ee.cmd -- run an Editing Engine tool with the Editing Engine Python (Windows). "ee list" shows the tools.
rem In Git Bash, use the "ee" file next to this one: cmd.exe cuts a link with "&" in it.
if not exist "%~dp0.venv\Scripts\python.exe" (
  echo Editing Engine is not set up yet: run  powershell -ExecutionPolicy Bypass -File "%~dp0setup\setup.ps1"
  exit /b 2
)
rem One block: cmd.exe reads it whole before it runs, so "ee update" can replace this file safely.
("%~dp0.venv\Scripts\python.exe" "%~dp0ee.py" %*) & exit /b
