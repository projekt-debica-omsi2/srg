@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not defined MONIS_PY set "MONIS_PY=python"
"%MONIS_PY%" -X utf8 -B sync.py %*
exit /b %errorlevel%
