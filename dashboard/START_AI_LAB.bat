@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente non installato. Eseguire .\install.bat prima.
  exit /b 1
)
".venv\Scripts\python.exe" -c "import fastapi,uvicorn,psutil" >nul 2>&1
if errorlevel 1 (
  echo Dipendenze mancanti o installazione incompleta. Eseguire .\install.bat
  exit /b 1
)
if not defined AI_LAB_HOST set "AI_LAB_HOST=127.0.0.1"
if not defined AI_LAB_PORT set "AI_LAB_PORT=8000"
echo AI-LAB API: http://%AI_LAB_HOST%:%AI_LAB_PORT%
echo Swagger:   http://%AI_LAB_HOST%:%AI_LAB_PORT%/docs
".venv\Scripts\python.exe" -m uvicorn server.app:app --host %AI_LAB_HOST% --port %AI_LAB_PORT%
exit /b %errorlevel%
