@echo off
REM AI Career Assistant - start the app. Double-click this file; keep the window open while you use it.
cd /d "%~dp0"
if not exist .venv (
  echo Primero ejecuta install.bat  /  Run install.bat first.
  pause
  exit /b 1
)
call .venv\Scripts\activate.bat
cd backend
python -m app
pause
