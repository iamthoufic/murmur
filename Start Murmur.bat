@echo off
title Murmur
cd /d "%~dp0"
python -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>nul
if not errorlevel 1 (
  python app\server.py
  pause
  exit /b
)
py -3 -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>nul
if not errorlevel 1 (
  py -3 app\server.py
  pause
  exit /b
)
echo Murmur needs Python 3.9 or newer, which is free.
echo.
echo 1. Install it from https://www.python.org/downloads/
echo 2. On the first screen, tick "Add python.exe to PATH".
echo 3. Open "Start Murmur.bat" again.
echo.
pause
