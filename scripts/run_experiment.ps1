<#
.SYNOPSIS
  One-command local scaling experiment: start the app, wait until healthy, run load_test.py, stop the app.

.EXAMPLE
  .\scripts\run_experiment.ps1 -Concurrency "1,10,50,100" -Processes 4
  .\scripts\run_experiment.ps1 -Path /api/health -Requests 500 -ServerCores 1

.NOTES
  - No Azure calls; everything runs on this machine.
  - venv\Scripts\python.exe is a launcher that starts the real python.exe as a child process,
    so CPU pinning is applied to that child.
  - The app is pinned to the first -ServerCores cores; the load tester runs on the remaining cores,
    so they don't fight over the same CPU (see Failure Ledger F-001).
#>
param(
    [string]$Path = "/api/health",
    [string]$Concurrency = "1,10,50,100",
    [int]$Requests = 1000,
    [int]$Processes = 4,
    [int]$ServerCores = 1,
    [int]$Port = 8011
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$py = Join-Path $repo "venv\Scripts\python.exe"

$busy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($busy) { throw "Port $Port is already in use by process $($busy[0].OwningProcess). Stop it or pass -Port." }

function Get-RealPython($launcher) {
    for ($i = 0; $i -lt 50; $i++) {
        $child = Get-CimInstance Win32_Process -Filter "ParentProcessId=$($launcher.Id)" | Where-Object Name -eq "python.exe"
        if ($child) { return Get-Process -Id $child[0].ProcessId }
        Start-Sleep -Milliseconds 100
    }
    return $launcher
}

$launcher = Start-Process $py -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$Port" `
    -WorkingDirectory $repo -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput "$env:TEMP\experiment_server_out.txt" -RedirectStandardError "$env:TEMP\experiment_server_err.txt"
$server = Get-RealPython $launcher

try {
    $server.ProcessorAffinity = [IntPtr]([long][math]::Pow(2, $ServerCores) - 1)

    $ready = $false
    for ($i = 0; $i -lt 60 -and -not $ready; $i++) {
        Start-Sleep -Milliseconds 500
        try { $ready = (Invoke-WebRequest "http://127.0.0.1:$Port/api/health" -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200 } catch {}
    }
    if (-not $ready) { throw "App did not become healthy. See $env:TEMP\experiment_server_err.txt" }

    Write-Host "App ready (pid $($server.Id), pinned to $ServerCores core(s)). Running load test..."
    $server.Refresh(); $cpuBefore = $server.TotalProcessorTime.TotalSeconds

    Push-Location $repo
    try {
        & $py scripts\load_test.py --url "http://127.0.0.1:$Port" --path $Path `
            --requests $Requests --concurrency $Concurrency --processes $Processes
    } finally { Pop-Location }

    $server.Refresh()
    $levels = ($Concurrency -split ",").Count
    $cpuMs = 1000 * ($server.TotalProcessorTime.TotalSeconds - $cpuBefore) / ($Requests * $levels)
    Write-Host ("App CPU per request: {0:N2} ms  ->  max ~{1:N0} requests/sec per core" -f $cpuMs, (1000 / $cpuMs))
}
finally {
    foreach ($p in @($server, $launcher)) { try { if (-not $p.HasExited) { $p.Kill() } } catch {} }
}
