@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente non installato. Eseguire .\install.bat
  exit /b 1
)
".venv\Scripts\python.exe" -m unittest discover -s tests -v
exit /b %errorlevel%
