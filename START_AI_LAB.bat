@echo off
setlocal EnableExtensions
cd /d "%~dp0"
if not defined AI_LAB_HOST set AI_LAB_HOST=127.0.0.1
if not defined AI_LAB_PORT set AI_LAB_PORT=8000
if not defined AI_LAB_DASHBOARD_PORT set AI_LAB_DASHBOARD_PORT=8780

if not exist ".venv\Scripts\python.exe" (
  echo Ambiente non installato: avvio installazione automatica...
  call "%~dp0install.bat"
  if errorlevel 1 exit /b 1
)

".venv\Scripts\python.exe" -c "import fastapi, pydantic, pydantic_core; import struct; raise SystemExit(0 if struct.calcsize('P') * 8 == 64 else 1)" >nul 2>&1
if errorlevel 1 (
  echo Ambiente virtuale incompatibile o corrotto: ricreazione automatica...
  call "%~dp0install.bat"
  if errorlevel 1 exit /b 1
)

".venv\Scripts\python.exe" launcher.py
