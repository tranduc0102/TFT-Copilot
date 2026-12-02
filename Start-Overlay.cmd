@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Create .venv and install requirements-overlay.txt first. See README.md.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -c "import PySide6, yaml" >nul 2>nul
if errorlevel 1 (
  echo Install overlay dependencies: .venv\Scripts\python.exe -m pip install -r requirements-overlay.txt
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "run_overlay.py"
