param([switch]$IncludeBackend)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\activate.ps1"
Push-Location $projectRoot
try {
    if ($IncludeBackend) {
        & "$PSScriptRoot\verify-phase4.ps1"
    }
    $env:USERPROFILE = Join-Path $projectRoot '.cache\streamlit-home'
    [System.IO.Directory]::CreateDirectory($env:USERPROFILE) | Out-Null
    python -m ruff check backend frontend tests/frontend
    if ($LASTEXITCODE -ne 0) { throw 'Lint check failed.' }
    python -m ruff format --check backend frontend tests/frontend
    if ($LASTEXITCODE -ne 0) { throw 'Formatting check failed.' }
    $log = Join-Path $projectRoot ("logs\phase5-{0}.log" -f (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
    python -u -m pytest tests/frontend -v --tb=short | Tee-Object -FilePath $log
    if ($LASTEXITCODE -ne 0) { throw "Phase 5 verification failed. See $log" }
    Write-Output "Test report saved to $log"
}
finally {
    Pop-Location
}
