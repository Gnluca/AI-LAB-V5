@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo.
echo ============================================================
echo  AI-LAB 7.2 - Installazione Windows
echo ============================================================
echo.

REM Use a 64-bit Python version with prebuilt Windows wheels.
py -3.13-64 --version >nul 2>&1
if errorlevel 1 (
    echo ERRORE: Python 3.13 a 64 bit non trovato.
    echo Installare Python 3.13 x64 e abilitare il Python Launcher.
    echo Download: https://www.python.org/downloads/windows/
    exit /b 1
)

REM Recreate an incompatible virtual environment (e.g. Python 3.15 32-bit).
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import struct,sys; raise SystemExit(0 if sys.version_info[:2] == (3,13) and struct.calcsize('P') == 8 else 1)" >nul 2>&1
    if errorlevel 1 (
        echo Ambiente .venv incompatibile: lo rinomino in .venv.old
        if exist ".venv.old" rmdir /s /q ".venv.old"
        move ".venv" ".venv.old"
        if errorlevel 1 exit /b 1
    )
)

if not exist ".venv\Scripts\python.exe" (
    py -3.13-64 -m venv .venv
    if errorlevel 1 goto :error
)

set "PYTHON=.venv\Scripts\python.exe"
"%PYTHON%" -m pip install --upgrade pip
if errorlevel 1 goto :error

"%PYTHON%" -m pip install -r requirements.txt
if errorlevel 1 goto :error

"%PYTHON%" -m pip install -e .
if errorlevel 1 goto :error

echo.
echo Installazione completata.
echo Avvio: START_AI_LAB.bat
echo Test:  TEST_AI_LAB.bat
exit /b 0

:error
echo.
echo ERRORE durante l'installazione. I passaggi successivi sono stati interrotti.
echo Controllare il messaggio precedente. Nessuna installazione e' stata dichiarata completata.
exit /b 1
