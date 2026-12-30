@echo off
setlocal
set "base=%~1"
if not defined base set "base=http://matixi.pl:8790/do-pobrania"
set "file=SRGMobile-TestGPS-1.6.12-RG.apk"
set "out=%~dp0%file%"
curl.exe -fsSL --max-time 120 "%base%/%file%" -o "%out%.part" || exit /b 1
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; if ([BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([IO.File]::ReadAllBytes($env:out+'.part'))).Replace('-','') -ne '2AF0A5F436724955968102D41CD4A34DF53D46DAC723D18D36E70746A27F32A5') {throw 'SHA256 mismatch'}; Move-Item -LiteralPath ($env:out+'.part') -Destination $env:out -Force -ErrorAction Stop; Write-Output 'SHA256 OK'"
exit /b %errorlevel%
