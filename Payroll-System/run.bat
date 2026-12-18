@echo off
setlocal
cd /d "%~dp0"
title PayFlow Payroll System

rem --- 1. Make sure the folder was extracted (not run from inside the zip) ---
if not exist "app.py" (
  echo.
  echo  app.py was not found next to run.bat.
  echo  You are probably opening this from INSIDE the zip file.
  echo  Right-click the zip file -^> "Extract All..." then run run.bat
  echo  from the extracted folder.
  echo.
  pause
  exit /b 1
)

rem --- 2. Find a working Python (py launcher first, then python) ---
set PY=
py -3 --version >nul 2>nul && set PY=py -3
if not defined PY (
  python --version >nul 2>nul && set PY=python
)
if not defined PY (
  echo.
  echo  Python was not found on this computer.
  echo  1. Download it from https://www.python.org/downloads/
  echo  2. In the installer, TICK "Add python.exe to PATH"
  echo  3. Run this file again.
  echo  ^(If Windows opened the Microsoft Store, ignore it and install from python.org^)
  echo.
  pause
  exit /b 1
)

echo Using:
%PY% --version
echo.

rem --- 3. Start PayFlow (app.py opens your browser by itself) ---
%PY% app.py

echo.
echo PayFlow has stopped. If you see an error message above,
echo take a screenshot of it so it can be fixed.
pause
