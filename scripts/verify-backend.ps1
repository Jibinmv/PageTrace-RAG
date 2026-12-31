# Offline backend checks with isolated storage and an ephemeral loopback listener.
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\activate.ps1"
Push-Location $projectRoot
try {
    python -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'Dependency verification failed.' }
    python -m ruff check backend tests/backend
    if ($LASTEXITCODE -ne 0) { throw 'Lint check failed.' }
    python -m ruff format --check backend tests/backend
    if ($LASTEXITCODE -ne 0) { throw 'Formatting check failed.' }
    $log = Join-Path $projectRoot ("logs\phase2-{0}.log" -f (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
    python -u -m pytest -v -s tests/backend --tb=short | Tee-Object -FilePath $log
    if ($LASTEXITCODE -ne 0) { throw "Backend tests failed. See $log" }
    Write-Output "Backend report saved to $log"
}
finally {
    Pop-Location
}
