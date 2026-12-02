@echo off
REM AI Career Assistant - one-time setup on Windows. Double-click this file.
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python no esta instalado. Instalalo desde https://www.python.org/downloads/ y marca "Add python.exe to PATH".
  echo Python is not installed. Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
  pause
  exit /b 1
)
if not exist .venv (
  py -3 -m venv .venv || goto :fail
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip >nul
python -m pip install -r backend\requirements.txt || goto :fail
echo.
echo Listo. Ahora abre "start.bat".  /  Done. Now open "start.bat".
pause
exit /b 0
:fail
echo La instalacion fallo. / Setup failed.
pause
exit /b 1
