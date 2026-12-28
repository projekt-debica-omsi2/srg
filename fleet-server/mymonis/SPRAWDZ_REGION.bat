@echo off
setlocal
pushd "%~dp0" || exit /b 1
python -X utf8 -B check_region.py %*
set "rc=%ERRORLEVEL%"
popd
exit /b %rc%
