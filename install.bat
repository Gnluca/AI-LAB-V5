@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "VENV_PY=.venv\Scripts\python.exe"
if exist "%VENV_PY%" goto :reuse_environment
if exist ".venv" goto :invalid_environment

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
echo [AI-LAB] Creazione dell'ambiente virtuale...
%PYTHON_CMD% -m venv .venv
if errorlevel 1 goto :failed
goto :environment_ready

:reuse_environment
"%VENV_PY%" -c "import struct,sys; raise SystemExit(0 if struct.calcsize('P') * 8 == 64 and (3,11) <= sys.version_info[:2] <= (3,13) else 1)" >nul 2>&1
if errorlevel 1 goto :invalid_environment
echo [AI-LAB] Riutilizzo dell'ambiente esistente; nessun file verra' cancellato.

:environment_ready
"%VENV_PY%" -m pip install --upgrade pip setuptools wheel
if errorlevel 1 goto :failed
"%VENV_PY%" -m pip install --upgrade -r requirements.txt
if errorlevel 1 goto :failed
"%VENV_PY%" -m pip install --no-cache-dir -e .
if errorlevel 1 goto :failed
"%VENV_PY%" -c "import fastapi, pydantic, pydantic_core; print('Dipendenze native OK')"
if errorlevel 1 goto :failed

echo.
echo AI-LAB installato correttamente.
echo Avvio PowerShell: .\START_AI_LAB.bat
echo Avvio cmd: START_AI_LAB.bat
echo I dati in data\ e le configurazioni non sono stati modificati.
exit /b 0

:invalid_environment
echo.
echo ERRORE: .venv esiste ma non e' un ambiente Python 64-bit valido.
echo Per conservarlo, rinominarlo o farne una copia manualmente prima di reinstallare.
exit /b 1

:failed
echo.
echo ERRORE: installazione o aggiornamento fallito. .venv e i dati del progetto non sono stati cancellati.
exit /b 1
