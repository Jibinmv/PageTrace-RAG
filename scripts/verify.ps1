# Local checks only. The Ollama probe uses the loopback API and a short test prompt.
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\activate.ps1"
Push-Location $projectRoot
try {
    python -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'Dependency check failed.' }
    python -m ruff check scripts tests/environment
    if ($LASTEXITCODE -ne 0) { throw 'Lint check failed.' }
    python -m ruff format --check scripts tests/environment
    if ($LASTEXITCODE -ne 0) { throw 'Formatting check failed.' }
    $log = Join-Path $projectRoot ("logs\phase1-{0}.log" -f (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
    python -u -m pytest -v -s tests/environment/test_setup.py tests/environment/test_models.py | Tee-Object -FilePath $log
    if ($LASTEXITCODE -ne 0) { throw "Phase 1 verification failed. See $log" }
    Write-Output "Verification report saved to $log"
}
finally {
    Pop-Location
}
