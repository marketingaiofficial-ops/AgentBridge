@echo off
rem Double-click this file to start AgentBridge.
setlocal
cd /d "%~dp0"
title AgentBridge

where py >nul 2>nul
if not errorlevel 1 goto use_py
where python >nul 2>nul
if not errorlevel 1 goto use_python

echo.
echo   Python is not installed on this computer.
echo.
echo   1. Download it from https://www.python.org/downloads/
echo   2. In the installer, tick "Add python.exe to PATH"
echo   3. Double-click start.bat again
echo.
pause
exit /b 1

:use_py
py -3 start.py %*
goto finished

:use_python
python start.py %*

:finished
if not "%errorlevel%"=="0" (
  echo.
  echo   AgentBridge did not start. The message above says why.
  pause
  exit /b 1
)
