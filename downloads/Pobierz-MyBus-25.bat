@echo off
setlocal
set "base=%~1"
if not defined base set "base=http://matixi.pl:8790/do-pobrania"
set "file=myBus-MONIS-test25.apk"
set "out=%~dp0%file%"
curl.exe -fsSL --max-time 120 "%base%/%file%" -o "%out%.part" || exit /b 1
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; if ([BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([IO.File]::ReadAllBytes($env:out+'.part'))).Replace('-','') -ne '5DED8694636F2C107937E298A800580A4359E31E3BD8A4EF70E5ACF143729185') {throw 'SHA256 mismatch'}; Move-Item -LiteralPath ($env:out+'.part') -Destination $env:out -Force -ErrorAction Stop; Write-Output 'SHA256 OK'"
exit /b %errorlevel%
