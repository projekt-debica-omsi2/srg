param(
    [Parameter(Mandatory = $true)][string]$ServerDirectory,
    [Parameter(Mandatory = $true)][string]$PythonExe,
    [ValidateRange(1, 65535)][int]$Port = 8790,
    [ValidateRange(2, 60)][int]$CheckSeconds = 5,
    [ValidateRange(10, 300)][int]$HealthSeconds = 30,
    [ValidateRange(30, 600)][int]$StartupGraceSeconds = 120
)
$ErrorActionPreference = 'Stop'
$ServerDirectory = (Resolve-Path -LiteralPath $ServerDirectory).Path
$PythonExe = (Resolve-Path -LiteralPath $PythonExe).Path
$serverScript = Join-Path $ServerDirectory 'server.py'
if (-not (Test-Path -LiteralPath $serverScript)) { throw 'Missing server.py' }
$logDirectory = Join-Path $ServerDirectory 'logs'
$null = New-Item -ItemType Directory -Force -Path $logDirectory
$watchdogLog = Join-Path $logDirectory 'watchdog.log'
$pidFile = Join-Path $logDirectory 'watchdog-server.json'
$mutex = New-Object System.Threading.Mutex($false, "Global\SRG_myBus_autostart_$Port")
$ownsMutex = $false
$serverProcess = $null

function Write-WatchdogLog([string]$message) {
    if ((Test-Path -LiteralPath $watchdogLog) -and (Get-Item -LiteralPath $watchdogLog).Length -gt 1MB) {
        Move-Item -LiteralPath $watchdogLog -Destination ($watchdogLog + '.1') -Force
    }
    Add-Content -LiteralPath $watchdogLog -Encoding UTF8 -Value ('{0:o} {1}' -f (Get-Date), $message)
}
function Test-Listener {
    $listeners = [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
    return [bool]($listeners | Where-Object { $_.Port -eq $Port })
}
function Test-ServerHealth {
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$Port/api/vehicles" -TimeoutSec 5
        return $response.StatusCode -eq 200
    } catch { return $false }
}
try {
    try { $ownsMutex = $mutex.WaitOne(0) }
    catch [System.Threading.AbandonedMutexException] { $ownsMutex = $true }
    if (-not $ownsMutex) { return }
    Write-WatchdogLog "Watchdog started; port=$Port"
    $lastLaunch = [datetime]::MinValue
    $lastHealth = [datetime]::MinValue
    $failures = 0
    while ($true) {
        try {
            if ($null -ne $serverProcess) { $serverProcess.Refresh() }
            $ownedAlive = $null -ne $serverProcess -and -not $serverProcess.HasExited
            $listening = Test-Listener
            if (-not $listening) {
                # Do not create duplicates while the process is still starting.
                if (-not $ownedAlive) {
                    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
                    $serverProcess = Start-Process -FilePath $PythonExe -ArgumentList @(
                        ('"{0}"' -f $serverScript), '--data', 'dane', '--assets', '.',
                        '--host', '0.0.0.0', '--port', "$Port"
                    ) -WorkingDirectory $ServerDirectory -WindowStyle Hidden -PassThru `
                        -RedirectStandardOutput (Join-Path $logDirectory "server-$stamp.out.log") `
                        -RedirectStandardError (Join-Path $logDirectory "server-$stamp.err.log")
                    $lastLaunch = Get-Date
                    $failures = 0
                    @{ pid = $serverProcess.Id; launched = $lastLaunch.ToUniversalTime().ToString('o'); port = $Port } |
                        ConvertTo-Json | Set-Content -LiteralPath $pidFile -Encoding UTF8
                    Write-WatchdogLog "Server started; pid=$($serverProcess.Id)"
                } elseif (((Get-Date) - $lastLaunch).TotalSeconds -ge $StartupGraceSeconds) {
                    Write-WatchdogLog "Owned server did not bind; restarting pid=$($serverProcess.Id)"
                    $serverProcess.Kill()
                    $serverProcess.WaitForExit(5000) | Out-Null
                }
            } elseif (((Get-Date) - $lastHealth).TotalSeconds -ge $HealthSeconds) {
                $lastHealth = Get-Date
                if (Test-ServerHealth) { $failures = 0 }
                else {
                    $failures++
                    Write-WatchdogLog "Health check failed; consecutive=$failures"
                    # Only restart a process launched by this watchdog, never an unknown listener.
                    if ($ownedAlive -and $failures -ge 3 -and ((Get-Date) - $lastLaunch).TotalSeconds -ge $StartupGraceSeconds) {
                        Write-WatchdogLog "Owned server unresponsive; restarting pid=$($serverProcess.Id)"
                        $serverProcess.Kill()
                        $serverProcess.WaitForExit(5000) | Out-Null
                        $failures = 0
                    }
                }
            }
        } catch { Write-WatchdogLog ('Watchdog error: ' + $_.Exception.Message) }
        Start-Sleep -Seconds $CheckSeconds
    }
} finally {
    if ($ownsMutex) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
