param(
    [Parameter(Mandatory = $true)][string]$ProjectRoot,
    [Parameter(Mandatory = $true)][ValidateRange(1024, 65535)][int]$BackendPort,
    [Parameter(Mandatory = $true)][ValidateRange(1024, 65535)][int]$Port
)

$ErrorActionPreference = 'Stop'
$npmCommand = Get-Command npm.cmd -ErrorAction Stop
$apiTarget = "http://127.0.0.1:$BackendPort"
$env:VITE_API_TARGET = $apiTarget
Push-Location (Join-Path $ProjectRoot 'frontend')
try { & $npmCommand.Source run dev -- --host 127.0.0.1 --strictPort --port $Port }
finally { Pop-Location }
