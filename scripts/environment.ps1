# Dot-source in a project PowerShell process. No permanent environment changes.
$projectRoot = Split-Path -Parent $PSScriptRoot
$env:PYTHONNOUSERSITE = '1'
$env:PIP_REQUIRE_VIRTUALENV = '1'
$env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
$env:PIP_CACHE_DIR = Join-Path $projectRoot '.cache\pip'
$env:TEMP = Join-Path $projectRoot '.cache\tmp'
$env:TMP = $env:TEMP
$env:TMPDIR = $env:TEMP
$env:HF_HOME = Join-Path $projectRoot '.cache\huggingface'
$env:HF_HUB_CACHE = Join-Path $env:HF_HOME 'hub'
$env:HF_HUB_OFFLINE = '1'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
$env:ANONYMIZED_TELEMETRY = 'False'
$env:STREAMLIT_BROWSER_GATHER_USAGE_STATS = 'false'
$env:TOKENIZERS_PARALLELISM = 'false'
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '4'
$env:RUFF_CACHE_DIR = Join-Path $projectRoot '.cache\ruff'
$pytestCache = Join-Path $projectRoot '.cache\pytest'
foreach ($dir in @($env:TEMP, $env:PIP_CACHE_DIR, $env:HF_HUB_CACHE, $env:RUFF_CACHE_DIR, $pytestCache)) {
    [System.IO.Directory]::CreateDirectory($dir) | Out-Null
}
