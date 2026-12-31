# Full document backend and chat regression suite. Requires the local Ollama service.
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\activate.ps1"
Push-Location $projectRoot
try {
    python -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'Dependency verification failed.' }
    python -m ruff check backend tests/backend tests/rag
    if ($LASTEXITCODE -ne 0) { throw 'Lint check failed.' }
    python -m ruff format --check backend tests/backend tests/rag
    if ($LASTEXITCODE -ne 0) { throw 'Formatting check failed.' }
    $log = Join-Path $projectRoot ("logs\phase3-{0}.log" -f (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
    python -u -m pytest -v -s tests/backend tests/rag --tb=short | Tee-Object -FilePath $log
    if ($LASTEXITCODE -ne 0) { throw "Backend or RAG verification failed. See $log" }
    Write-Output "Phase 3 report saved to $log"
}
finally {
    Pop-Location
}
