$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding
try {
 Add-Type -AssemblyName System.Runtime.WindowsRuntime
 $null = [Windows.Devices.Geolocation.Geolocator, Windows.Devices.Geolocation, ContentType=WindowsRuntime]
 $null = [Windows.Devices.Geolocation.Geoposition, Windows.Devices.Geolocation, ContentType=WindowsRuntime]
 $locator = New-Object Windows.Devices.Geolocation.Geolocator
 $locator.DesiredAccuracy = [Windows.Devices.Geolocation.PositionAccuracy]::High
 try { $locator.DesiredAccuracyInMeters = 10 } catch {}
 $locator.ReportInterval = 1000
 $locator.MovementThreshold = 0
 $asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.IsGenericMethod } | Select-Object -First 1
 while ($true) {
  try {
  $op = $locator.GetGeopositionAsync([TimeSpan]::FromSeconds(1), [TimeSpan]::FromSeconds(20))
  $task = $asTask.MakeGenericMethod([Windows.Devices.Geolocation.Geoposition]).Invoke($null,@($op))
  if (-not $task.Wait(25000)) { $op.Cancel(); throw 'Brak swiezej pozycji Windows - ponawiam odczyt' }
  $c = $task.Result.Coordinate
  $speed = $null; $bearing = $null
  if ($null -ne $c.Speed -and -not [double]::IsNaN([double]$c.Speed) -and -not [double]::IsInfinity([double]$c.Speed)) { $speed = [double]$c.Speed }
  if ($null -ne $c.Heading -and -not [double]::IsNaN([double]$c.Heading) -and -not [double]::IsInfinity([double]$c.Heading)) { $bearing = [double]$c.Heading }
  @{lat=$c.Latitude;lon=$c.Longitude;acc=$c.Accuracy;speed=$speed;bearing=$bearing;ts=[long](($c.Timestamp.UtcDateTime - [datetime]'1970-01-01').TotalMilliseconds)} | ConvertTo-Json -Compress | Write-Output
  } catch {
   $cause = $_.Exception
   while ($null -ne $cause.InnerException) { $cause = $cause.InnerException }
   if ($cause -is [System.UnauthorizedAccessException]) { throw $cause }
   @{error=('Chwilowy brak lokalizacji: ' + $cause.Message + '. Ponawiam odczyt.')} | ConvertTo-Json -Compress | Write-Output
  }
  Start-Sleep -Seconds 1
 }
} catch {
 $cause = $_.Exception
 while ($null -ne $cause.InnerException) { $cause = $cause.InnerException }
 $detail = $cause.Message
 if ($cause -is [System.UnauthorizedAccessException]) { $detail = 'Windows odmawia dostepu do lokalizacji. Wlacz lokalizacje i zezwol aplikacjom na dostep w ustawieniach prywatnosci Windows.' }
 @{error=$detail} | ConvertTo-Json -Compress | Write-Output
 exit 1
}
