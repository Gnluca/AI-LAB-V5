@echo off
setlocal EnableExtensions

cd /d "%~dp0"

set "AI_LAB_PROFILE=staging"
set "AI_LAB_HOST=127.0.0.1"
set "AI_LAB_PORT=8001"
set "AI_LAB_MASTER_LOOP_ENABLED=0"
set "AI_LAB_STATE_DIR=%~dp0data\staging"
set "AI_LAB_LOG_DIR=%~dp0logs\staging"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Ambiente virtuale mancante.
    exit /b 1
)

if not exist "data\staging" mkdir "data\staging"
if not exist "logs\staging" mkdir "logs\staging"

echo ===================================
echo AI-LAB V5 STAGING
echo ===================================
echo Profile: staging
echo API: http://127.0.0.1:8001
echo Master Loop: DISABLED
echo ===================================

".venv\Scripts\python.exe" -m uvicorn server.app:app --host 127.0.0.1 --port 8001 --workers 1

exit /b %errorlevel%
