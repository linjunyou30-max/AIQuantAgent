@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "PY="
if exist "%~dp0runtime\python\python.exe" set "PY=%~dp0runtime\python\python.exe"
if not defined PY set "PY=python"

echo Starting AIQuantAgent...
"%PY%" "%~dp0tools\launch_aiquant.py"
if errorlevel 1 (
  echo.
  echo AIQuantAgent failed to start. See logs\launcher_latest.log and logs\backend_latest.log
  pause
)
