param(
    [Parameter(Mandatory = $true)][string]$ProjectRoot,
    [Parameter(Mandatory = $true)][ValidateRange(1024, 65535)][int]$Port
)

$ErrorActionPreference = 'Stop'
$pythonPath = Join-Path $ProjectRoot 'backend\.venv\Scripts\python.exe'
Push-Location (Join-Path $ProjectRoot 'backend')
try { & $pythonPath -B -m uvicorn app.main:app --host 127.0.0.1 --port $Port }
finally { Pop-Location }
