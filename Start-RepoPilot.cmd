@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-repopilot.ps1"
if errorlevel 1 (
  echo.
  echo RepoPilot did not start. Read the error above, then press any key.
  pause >nul
)
