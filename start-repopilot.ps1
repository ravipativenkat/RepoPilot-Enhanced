param(
    [switch]$InstallDependencies
)

$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$backendDir = Join-Path $projectRoot 'backend'
$frontendDir = Join-Path $projectRoot 'frontend'
$pythonPath = Join-Path $backendDir '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    $existingRootPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
    if (Test-Path -LiteralPath $existingRootPython) { $pythonPath = $existingRootPython }
}

if (-not (Test-Path -LiteralPath $pythonPath)) {
    $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        & $pyLauncher.Source -3 -m venv (Join-Path $backendDir '.venv')
    } else {
        $pythonCommand = Get-Command python -ErrorAction Stop
        & $pythonCommand.Source -m venv (Join-Path $backendDir '.venv')
    }
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python environment. Install Python 3.11+ and try again.' }
}

$npmCommand = Get-Command npm.cmd -ErrorAction SilentlyContinue
if (-not $npmCommand) { throw 'Node.js 20+ with npm is required. Install it, restart PowerShell, then run this script again.' }

$pythonNeedsPackages = $false
& $pythonPath -c 'import fastapi, uvicorn' 2>$null
if ($LASTEXITCODE -ne 0) { $pythonNeedsPackages = $true }
$frontendNeedsPackages = -not (Test-Path -LiteralPath (Join-Path $frontendDir 'node_modules'))
if (($pythonNeedsPackages -or $frontendNeedsPackages) -and -not $InstallDependencies) {
    Write-Host 'First run needs project packages. Run: .\start-repopilot.ps1 -InstallDependencies' -ForegroundColor Yellow
    exit 1
}
if ($InstallDependencies) {
    & $pythonPath -m pip install -r (Join-Path $backendDir 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Backend package installation failed.' }
    Push-Location $frontendDir
    try { & $npmCommand.Source ci; if ($LASTEXITCODE -ne 0) { throw 'Frontend package installation failed.' } }
    finally { Pop-Location }
}

function Get-FreeLoopbackPort([int]$PreferredPort) {
    for ($candidate = $PreferredPort; $candidate -lt $PreferredPort + 20; $candidate++) {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $candidate)
        try { $listener.Start(); return $candidate }
        catch { }
        finally { $listener.Stop() }
    }
    throw "No free local port found near $PreferredPort."
}

$backendPort = Get-FreeLoopbackPort 8000
$frontendPort = Get-FreeLoopbackPort 5173
$backendRunner = Join-Path $projectRoot 'scripts\run-backend.ps1'
$frontendRunner = Join-Path $projectRoot 'scripts\run-frontend.ps1'

$backendArgs = @('-NoExit', '-ExecutionPolicy', 'Bypass', '-File', ('"{0}"' -f $backendRunner),
    '-ProjectRoot', ('"{0}"' -f $projectRoot), '-Port', "$backendPort") -join ' '
$frontendArgs = @('-NoExit', '-ExecutionPolicy', 'Bypass', '-File', ('"{0}"' -f $frontendRunner),
    '-ProjectRoot', ('"{0}"' -f $projectRoot), '-BackendPort', "$backendPort", '-Port', "$frontendPort") -join ' '
Start-Process -FilePath 'powershell.exe' -ArgumentList $backendArgs
Start-Process -FilePath 'powershell.exe' -ArgumentList $frontendArgs

Write-Host "RepoPilot backend: http://127.0.0.1:$backendPort" -ForegroundColor Cyan
Write-Host "RepoPilot frontend: http://127.0.0.1:$frontendPort" -ForegroundColor Green
Write-Host 'Two PowerShell windows opened. Close each with Ctrl+C when you are done.'
