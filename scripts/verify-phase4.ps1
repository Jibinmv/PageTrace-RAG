# Local model calls run serially. The longer evaluation datasets are opt-in.
param([switch]$Benchmarks)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\activate.ps1"
Push-Location $projectRoot
try {
    python -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'Dependency verification failed.' }
    python -m ruff check backend tests/advanced tests/backend tests/rag
    if ($LASTEXITCODE -ne 0) { throw 'Lint check failed.' }
    python -m ruff format --check backend tests/advanced tests/backend tests/rag
    if ($LASTEXITCODE -ne 0) { throw 'Formatting check failed.' }
    $log = Join-Path $projectRoot ("logs\phase4-{0}.log" -f (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
    python -u -m pytest -v -s tests/backend tests/rag tests/advanced --tb=short | Tee-Object -FilePath $log
    if ($LASTEXITCODE -ne 0) { throw "Phase 4 verification failed. See $log" }
    Write-Output "Test report saved to $log"
    if ($Benchmarks) {
        python -u -m backend.evaluation.benchmark
        if ($LASTEXITCODE -ne 0) { throw 'Benchmark failed.' }
        python -u -m backend.evaluation.benchmark --holdout
        if ($LASTEXITCODE -ne 0) { throw 'Additional benchmark failed.' }
    }
}
finally {
    Pop-Location
}
