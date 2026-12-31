@echo off
cd /d "%~dp0"
setlocal
if not defined MKS_PYTHON set "MKS_PYTHON=python"
"%MKS_PYTHON%" -B -X utf8 technical_live.py
exit /b %errorlevel%
