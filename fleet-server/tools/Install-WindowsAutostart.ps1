param(
    [Parameter(Mandatory = $true)][string]$ServerDirectory,
    [Parameter(Mandatory = $true)][string]$PythonExe
)
$ErrorActionPreference = 'Stop'
$ServerDirectory = (Resolve-Path -LiteralPath $ServerDirectory).Path
$PythonExe = (Resolve-Path -LiteralPath $PythonExe).Path
if (-not (Test-Path -LiteralPath (Join-Path $ServerDirectory 'server.py'))) { throw 'Missing server.py' }
$destination = Join-Path $ServerDirectory 'autostart_mybus.ps1'
$source = Join-Path $PSScriptRoot 'windows-watchdog.ps1'
$backupDirectory = Join-Path $ServerDirectory 'logs\autostart-backups'
$null = New-Item -ItemType Directory -Force -Path $backupDirectory
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
if (Test-Path -LiteralPath $destination) {
    Copy-Item -LiteralPath $destination -Destination (Join-Path $backupDirectory "$stamp-watchdog.ps1")
}
Copy-Item -LiteralPath $source -Destination $destination -Force
$startup = [Environment]::GetFolderPath('Startup')
$oldEntry = Join-Path $startup 'SRG myBus serwer.cmd'
if (Test-Path -LiteralPath $oldEntry) {
    Copy-Item -LiteralPath $oldEntry -Destination (Join-Path $backupDirectory "$stamp-startup.cmd")
    Remove-Item -LiteralPath $oldEntry
}
$powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut((Join-Path $startup 'SRG myBus serwer.lnk'))
$shortcut.TargetPath = $powershell
$shortcut.Arguments = '-NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" -ServerDirectory "{1}" -PythonExe "{2}"' -f $destination, $ServerDirectory, $PythonExe
$shortcut.WorkingDirectory = $ServerDirectory
$shortcut.WindowStyle = 7
$shortcut.Description = 'SRG / myBus server: start after Windows sign-in and recover after failure'
$shortcut.Save()
Write-Output 'Installed current-user logon startup. This is not a pre-logon Windows service.'
