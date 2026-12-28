$ErrorActionPreference='Stop'
$name='SRG-MONIS-Rozklad'
$dir=Join-Path $HOME 'Desktop\SRG_PANEL_GPS\monis-sync'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
Copy-Item -LiteralPath "$PSScriptRoot\sync.py","$PSScriptRoot\UPDATE.bat","$PSScriptRoot\launch.py" -Destination $dir
$python=(Get-Command pythonw.exe).Source
$command='"'+$dir+'\launch.py"'
$action=New-ScheduledTaskAction -Execute $python -Argument $command
$trigger=New-ScheduledTaskTrigger -Daily -At "10:00"
$settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 10) -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 12) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$principal=New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType S4U -RunLevel Limited
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force
