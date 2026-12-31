$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\activate.ps1"
Push-Location $projectRoot
try {
    python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
    if ($LASTEXITCODE -ne 0) { throw 'Backend stopped unexpectedly.' }
}
finally {
    Pop-Location
}
