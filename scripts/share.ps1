# Share Faseeh with testers through a temporary public HTTPS link (Cloudflare quick tunnel).
#
#   powershell -ExecutionPolicy Bypass -File scripts\share.ps1
#
# Opens two windows (backend, app) and then prints the public link in this window.
# Keep this window open while testers use the app; press Ctrl+C here to stop sharing.
# Needs: the project set up (.venv, frontend\node_modules), Node.js, and cloudflared
#   (install once: winget install --id Cloudflare.cloudflared).

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Find-Exe($name, $candidates) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    foreach ($path in $candidates) { if (Test-Path $path) { return $path } }
    return $null
}

$cloudflared = Find-Exe "cloudflared" @("C:\Program Files (x86)\cloudflared\cloudflared.exe", "C:\Program Files\cloudflared\cloudflared.exe")
$npm = Find-Exe "npm" @("C:\Program Files\nodejs\npm.cmd")
$python = Join-Path $root ".venv\Scripts\python.exe"

if (-not $cloudflared) { Write-Host "cloudflared not found. Install it: winget install --id Cloudflare.cloudflared" -ForegroundColor Red; exit 1 }
if (-not $npm) { Write-Host "npm not found. Install Node.js: winget install OpenJS.NodeJS.LTS" -ForegroundColor Red; exit 1 }
if (-not (Test-Path $python)) { Write-Host "No .venv found. Run the setup in docs/guides/setup-and-troubleshooting.md first." -ForegroundColor Red; exit 1 }

$busy = Get-NetTCPConnection -State Listen -LocalPort 8000, 4173 -ErrorAction SilentlyContinue
if ($busy) {
    # Closing a terminal does not always stop the programs it started (e.g. node/uvicorn child processes).
    Write-Host "These programs are still using port 8000 or 4173:" -ForegroundColor Yellow
    $pids = $busy.OwningProcess | Sort-Object -Unique
    foreach ($id in $pids) {
        $proc = Get-Process -Id $id -ErrorAction SilentlyContinue
        Write-Host ("   PID {0}  {1}" -f $id, $(if ($proc) { $proc.ProcessName } else { "?" }))
    }
    $answer = Read-Host "Stop them now? (y/n)"
    if ($answer -notmatch '^[yY]') { Write-Host "Not started. Stop them yourself and run this again."; exit 1 }
    Stop-Process -Id $pids -Force
    Start-Sleep -Seconds 1
}

Write-Host "1/3 Starting the backend (new window)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$env:TRUST_PROXY_HEADERS='true'; & '$python' -m uvicorn app.main:app --host 127.0.0.1 --port 8000" -WorkingDirectory $root

Write-Host "2/3 Building and starting the app (new window)..." -ForegroundColor Cyan
$frontend = Join-Path $root "frontend"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$env:FASEEH_ALLOWED_HOSTS='.trycloudflare.com'; & '$npm' run build; & '$npm' exec -- vite preview --port 4173 --strictPort" -WorkingDirectory $frontend

Write-Host "   Waiting for the app to answer on http://127.0.0.1:4173 ..." -ForegroundColor DarkGray
$ready = $false
for ($i = 0; $i -lt 120; $i++) {
    try { Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:4173" -TimeoutSec 2 | Out-Null; $ready = $true; break } catch { Start-Sleep -Seconds 2 }
}
if (-not $ready) { Write-Host "The app did not start; check the two new windows for errors." -ForegroundColor Red; exit 1 }

Write-Host "3/3 Opening the public link. Send testers the https://....trycloudflare.com address printed below." -ForegroundColor Green
Write-Host "    (Ctrl+C here stops sharing; close the other two windows to stop the app.)" -ForegroundColor DarkGray
& $cloudflared tunnel --url http://127.0.0.1:4173
