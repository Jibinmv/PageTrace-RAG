# Run in a dedicated PowerShell process. Tests use isolated data below .cache.
param([switch]$Profile,[switch]$Benchmarks)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\activate.ps1"
Push-Location $projectRoot
try {
    $env:USERPROFILE = Join-Path $projectRoot '.cache\streamlit-home'
    [System.IO.Directory]::CreateDirectory($env:USERPROFILE) | Out-Null
    [System.IO.Directory]::CreateDirectory((Join-Path $projectRoot 'logs')) | Out-Null
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
    python -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'Dependency check failed.' }
    python -m ruff check backend frontend scripts tests
    if ($LASTEXITCODE -ne 0) { throw 'Lint failed.' }
    python -m ruff format --check backend frontend scripts tests
    if ($LASTEXITCODE -ne 0) { throw 'Formatting failed.' }
    python -u -m pytest tests -v --tb=short --durations=12 "--junitxml=logs/phase6-$stamp.xml" | Tee-Object -FilePath "logs/phase6-$stamp.log"
    if ($LASTEXITCODE -ne 0) { throw "Regression failed. See logs/phase6-$stamp.log" }
    if ($Profile) {
        python -u -m scripts.profile_phase6
        if ($LASTEXITCODE -ne 0) { throw 'Profiling failed.' }
    }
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
