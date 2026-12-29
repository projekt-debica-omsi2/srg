@echo off
setlocal
set "base=%~1"
if not defined base set "base=http://matixi.pl:8790/do-pobrania"
set "file=SRGMobile-TestGPS-1.6.7-RG.apk"
set "out=%~dp0%file%"
curl.exe -fsSL --max-time 120 "%base%/%file%" -o "%out%.part" || exit /b 1
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; if ([BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([IO.File]::ReadAllBytes($env:out+'.part'))).Replace('-','') -ne 'E9EC8F9EA0FB959F278182CDD93C541C06F42166304956B532F2F632A5918A64') {throw 'SHA256 mismatch'}; Move-Item -LiteralPath ($env:out+'.part') -Destination $env:out -Force -ErrorAction Stop; Write-Output 'SHA256 OK'"
exit /b %errorlevel%
