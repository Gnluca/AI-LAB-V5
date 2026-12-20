@echo off
setlocal EnableExtensions
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [NODE56] Ambiente mancante: avvio installazione...
    call "%~dp0INSTALL_NODE56.bat"
    if errorlevel 1 exit /b 1
)

if not defined NODE56_HOST set NODE56_HOST=0.0.0.0
if not defined NODE56_PORT set NODE56_PORT=8000

echo ===================================
echo AI-LAB NODE56 WORKER (%NODE56_HOST%:%NODE56_PORT%)
echo ===================================
".venv\Scripts\python.exe" -m uvicorn framework.node56_worker:app --host %NODE56_HOST% --port %NODE56_PORT%
