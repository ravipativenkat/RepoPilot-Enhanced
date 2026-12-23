param(
    [Parameter(Mandatory = $true)][string]$ProjectRoot,
    [Parameter(Mandatory = $true)][ValidateRange(1024, 65535)][int]$Port
)

$ErrorActionPreference = 'Stop'
$pythonPath = Join-Path $ProjectRoot 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    $existingRootPython = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
    if (Test-Path -LiteralPath $existingRootPython) { $pythonPath = $existingRootPython }
}
if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'Python environment not found. Run start-repopilot.ps1 -InstallDependencies.' }
Push-Location (Join-Path $ProjectRoot 'backend')
try { & $pythonPath -B -m uvicorn app.main:app --host 127.0.0.1 --port $Port }
finally { Pop-Location }
