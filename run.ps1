<#
  Start the whole PulseNotify stack with one command.

    .\run.ps1          Full stack: Postgres + Redis (Docker), migrations,
                       Celery worker + beat (own windows), Django server here.
    .\run.ps1 -Lite    No Docker: SQLite + eager Celery, Django server only.

  Press Ctrl+C to stop. The worker and beat windows close with it.
  Docker containers keep running; stop them with: docker compose stop
#>
param([switch]$Lite)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$celery = Join-Path $PSScriptRoot '.venv\Scripts\celery.exe'
if (-not (Test-Path $python)) {
    Write-Host 'No .venv found. Create it first:' -ForegroundColor Red
    Write-Host '  python -m venv .venv; .\.venv\Scripts\pip install -r requirements.txt'
    exit 1
}

if ($Lite) {
    $env:DJANGO_SETTINGS_MODULE = 'pulsenotify.settings.local_sqlite'
    Write-Host '==> Lite mode (SQLite, eager Celery)' -ForegroundColor Cyan
    & $python manage.py migrate
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    & $python manage.py runserver
    exit $LASTEXITCODE
}

Write-Host '==> Starting Postgres + Redis (Docker)' -ForegroundColor Cyan
docker compose up -d --wait
if ($LASTEXITCODE) {
    Write-Host 'Docker failed. Is Docker Desktop running? Or use: .\run.ps1 -Lite' -ForegroundColor Red
    exit 1
}

Write-Host '==> Applying migrations' -ForegroundColor Cyan
& $python manage.py migrate
if ($LASTEXITCODE) { exit $LASTEXITCODE }

Write-Host '==> Starting Celery worker and beat' -ForegroundColor Cyan
# --pool=solo: the default prefork pool does not work on Windows.
$worker = Start-Process $celery -PassThru -WorkingDirectory $PSScriptRoot `
    -ArgumentList '-A pulsenotify worker --loglevel=info --pool=solo'
$beat = Start-Process $celery -PassThru -WorkingDirectory $PSScriptRoot `
    -ArgumentList '-A pulsenotify beat --loglevel=info'

try {
    Write-Host '==> Django server at http://127.0.0.1:8000  (Ctrl+C to stop)' -ForegroundColor Green
    & $python manage.py runserver
}
finally {
    Write-Host '==> Stopping Celery' -ForegroundColor Cyan
    foreach ($p in $worker, $beat) {
        if ($p -and -not $p.HasExited) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue }
    }
}
