@echo off
setlocal
if "%~3"=="" exit /b 2
curl.exe --fail --silent --show-error --noproxy "*" --max-time 600 --retry 2 --max-filesize 650000000 --output "%~3" "%~1/mymonis/node-data/%~2.zip"
exit /b %errorlevel%
