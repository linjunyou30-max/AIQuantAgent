@echo off
echo Closing AIQuantAgent backend processes on port 8765...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8765') do taskkill /F /PID %%a >nul 2>nul
echo Done.
pause
