@echo off
setlocal
if exist "%~dp0Windows\mw.exe" (
  "%~dp0Windows\mw.exe" %*
) else (
  python -B "%~dp0mw.py" %*
)
exit /b %errorlevel%
