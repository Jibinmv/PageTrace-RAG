# Windows bootstrap for this project only. Run in a fresh PowerShell process.
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\environment.ps1"

Push-Location $projectRoot
try {
    foreach ($dir in @('models', 'logs', 'backend', 'frontend', 'data\uploads',
                       'data\database', 'data\chroma', 'data\exports')) {
        [System.IO.Directory]::CreateDirectory((Join-Path $projectRoot $dir)) | Out-Null
    }

    if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
        py -3.12 -I -B -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 virtual environment creation failed.' }
    }
    . "$PSScriptRoot\activate.ps1"
    python -I -c "import sys; sys.exit(0 if sys.version_info[:3] == (3,12,8) and sys.prefix != sys.base_prefix else 1)"
    if ($LASTEXITCODE -ne 0) { throw 'Use an isolated Python 3.12.8 environment.' }

    python -m pip install --only-binary=:all: --timeout 120 --retries 6 -r requirements.txt -c requirements/windows-py312.lock
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
    python -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'The dependencies conflict.' }

    python scripts/download_minilm.py
    if ($LASTEXITCODE -ne 0) { throw 'MiniLM setup failed.' }
}
finally {
    Pop-Location
}
