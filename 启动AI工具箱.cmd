@echo off
setlocal
cd /d "%~dp0"
if exist "Windows\MotionWeave.exe" (
  start "" "%~dp0Windows\MotionWeave.exe"
  exit /b
)
set PYTHONUTF8=1
python -B mw.py studio
if errorlevel 1 pause
