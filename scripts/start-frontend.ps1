$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\activate.ps1"
Push-Location $projectRoot
try {
    # Keep Streamlit's machine ID and user-level settings in this workspace.
    $env:USERPROFILE = Join-Path $projectRoot '.cache\streamlit-home'
    [System.IO.Directory]::CreateDirectory($env:USERPROFILE) | Out-Null
    python -m streamlit run frontend/app.py --server.port 8501
    if ($LASTEXITCODE -ne 0) { throw 'Streamlit stopped unexpectedly.' }
}
finally {
    Pop-Location
}
