@echo off

cd /d D:\AI-LAB-V5

if not exist ".venv\Scripts\python.exe" (
    echo ERRORE: ambiente virtuale non trovato.
    pause
    exit /b 1
)

echo Avvio dashboard AI-LAB-V5...

start "AI-LAB Dashboard" /min ".venv\Scripts\python.exe" "dashboard.py"

timeout /t 2 /nobreak >nul

start "" "http://127.0.0.1:8780"