<#
.SYNOPSIS
  Lesson 1.4 freeze test: start the app pinned to 1 core in a throwaway folder,
  warm it up, run scripts\freeze_test.py with a synthetic PDF, stop the app.
#>
param([int]$Pages = 50, [int]$Port = 8012)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$py = Join-Path $repo "venv\Scripts\python.exe"
$work = Join-Path $env:TEMP "scaling_freeze"

if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) { throw "Port $Port is busy." }
Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
New-Item -ItemType Directory $work | Out-Null
Copy-Item (Join-Path $repo ".env") $work
& $py (Join-Path $repo "scripts\make_test_pdf.py") --pages $Pages --out "$work\test.pdf" | Out-Null
& $py (Join-Path $repo "scripts\make_test_pdf.py") --pages 2 --out "$work\warm.pdf" | Out-Null

$launcher = Start-Process $py -ArgumentList "-m", "uvicorn", "app.main:app", "--app-dir", $repo, "--host", "127.0.0.1", "--port", "$Port" `
    -WorkingDirectory $work -PassThru -WindowStyle Hidden -RedirectStandardOutput "$work\out.txt" -RedirectStandardError "$work\err.txt"
$server = $null
for ($i = 0; $i -lt 50 -and -not $server; $i++) {
    $child = Get-CimInstance Win32_Process -Filter "ParentProcessId=$($launcher.Id)" | Where-Object Name -eq "python.exe"
    if ($child) { $server = Get-Process -Id $child[0].ProcessId }
    Start-Sleep -Milliseconds 100
}
if (-not $server) { $server = $launcher }

try {
    $server.ProcessorAffinity = 1
    for ($i = 0; $i -lt 60; $i++) {
        Start-Sleep -Milliseconds 500
        try { if ((Invoke-WebRequest "http://127.0.0.1:$Port/api/health" -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200) { break } } catch {}
    }
    # Warm-up upload so model loading isn't counted in the test.
    curl.exe -s -o NUL -H "X-Tenant-ID: scaling-test" -F "file=@$work\warm.pdf;type=application/pdf" "http://127.0.0.1:$Port/api/documents/upload"
    Push-Location (Join-Path $repo "scripts")
    try { & $py freeze_test.py --url "http://127.0.0.1:$Port" --file "$work\test.pdf" --tenant scaling-test }
    finally { Pop-Location }
}
finally {
    foreach ($p in @($server, $launcher)) { try { if (-not $p.HasExited) { $p.Kill() } } catch {} }
    Start-Sleep -Milliseconds 500
    Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
}
