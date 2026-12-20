@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo [NODE56] Ricerca Python 64-bit compatibile (3.13, 3.12 o 3.11)...
set "PYTHON_CMD="
for %%V in (3.13-64 3.12-64 3.11-64) do (
    if not defined PYTHON_CMD (
        py -%%V -c "import struct; raise SystemExit(0 if struct.calcsize('P') * 8 == 64 else 1)" >nul 2>&1
        if not errorlevel 1 set "PYTHON_CMD=py -%%V"
    )
)
if not defined PYTHON_CMD (
    echo ERRORE: serve Python 3.11, 3.12 o 3.13 a 64 bit.
    exit /b 1
)

if exist ".venv" rmdir /s /q ".venv"
%PYTHON_CMD% -m venv .venv
if errorlevel 1 goto :failed

set "VENV_PY=.venv\Scripts\python.exe"
"%VENV_PY%" -m pip install --upgrade pip setuptools wheel
if errorlevel 1 goto :failed
"%VENV_PY%" -m pip install --upgrade --force-reinstall -r requirements.txt
if errorlevel 1 goto :failed
"%VENV_PY%" -m pip install --no-cache-dir -e .
if errorlevel 1 goto :failed

echo.
echo [NODE56] Installazione completata. Avvio worker: .\START_NODE56.bat
exit /b 0

:failed
echo ERRORE: installazione Node56 fallita.
exit /b 1
