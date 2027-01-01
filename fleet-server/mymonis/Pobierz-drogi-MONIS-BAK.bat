@echo off
cd /d "%~dp0"
python -B -X utf8 build_local_roads.py %*
exit /b %errorlevel%
