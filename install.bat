@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo [AI-LAB] Ricerca Python 64-bit compatibile (3.13, 3.12 o 3.11)...
set "PYTHON_CMD="
for %%V in (3.13-64 3.12-64 3.11-64) do (
    if not defined PYTHON_CMD (
        py -%%V -c "import struct; raise SystemExit(0 if struct.calcsize('P') * 8 == 64 else 1)" >nul 2>&1
        if not errorlevel 1 set "PYTHON_CMD=py -%%V"
    )
)
if not defined PYTHON_CMD (
    echo ERRORE: serve Python 3.11, 3.12 o 3.13 a 64 bit.
    echo Installare Python 64-bit da https://www.python.org/downloads/windows/
    exit /b 1
)

echo [AI-LAB] Interprete selezionato: %PYTHON_CMD%
if exist ".venv" (
    echo [AI-LAB] Rimozione ambiente virtuale precedente per evitare conflitti binari...
    rmdir /s /q ".venv"
)
%PYTHON_CMD% -m venv .venv
if errorlevel 1 goto :failed

set "VENV_PY=.venv\Scripts\python.exe"
"%VENV_PY%" -m pip install --upgrade pip setuptools wheel
if errorlevel 1 goto :failed
"%VENV_PY%" -m pip install --upgrade --force-reinstall -r requirements.txt
if errorlevel 1 goto :failed
"%VENV_PY%" -m pip install --no-cache-dir -e .
if errorlevel 1 goto :failed
"%VENV_PY%" -c "import fastapi, pydantic, pydantic_core; print('Dipendenze native OK')"
if errorlevel 1 goto :failed

echo.
echo AI-LAB installato correttamente.
echo Avvio PowerShell: .\START_AI_LAB.bat
echo Avvio cmd: START_AI_LAB.bat
exit /b 0

:failed
echo.
echo ERRORE: installazione fallita. Il vecchio ambiente e' stato rimosso.
exit /b 1
