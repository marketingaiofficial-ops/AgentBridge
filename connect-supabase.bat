@echo off
rem Double-click this file to connect AgentBridge to a Supabase database.
setlocal
cd /d "%~dp0"
title AgentBridge - connect Supabase

where py >nul 2>nul
if not errorlevel 1 goto use_py
where python >nul 2>nul
if not errorlevel 1 goto use_python

echo.
echo   Python is not installed on this computer.
echo   Get it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
echo.
pause
exit /b 1

:use_py
py -3 connect_supabase.py %*
goto finished

:use_python
python connect_supabase.py %*

:finished
if not "%errorlevel%"=="0" (
  echo.
  echo   Not connected yet. You can run this again any time.
  pause
  exit /b 1
)
