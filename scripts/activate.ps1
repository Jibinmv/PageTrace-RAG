# Run with . .\scripts\activate.ps1 in a dedicated PowerShell session.
. "$PSScriptRoot\environment.ps1"
. "$projectRoot\.venv\Scripts\Activate.ps1"
if ((Get-Command python.exe).Source -ne "$projectRoot\.venv\Scripts\python.exe") {
    throw 'The project Python interpreter is not first on PATH.'
}
