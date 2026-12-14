@echo off
rem ee.cmd -- run an Engine Edit tool with the Engine Edit Python (Windows). "ee list" shows the tools.
if not exist "%~dp0.venv\Scripts\python.exe" (
  echo Engine Edit is not set up yet: run  powershell -ExecutionPolicy Bypass -File "%~dp0setup\setup.ps1"
  exit /b 2
)
"%~dp0.venv\Scripts\python.exe" "%~dp0ee.py" %*
