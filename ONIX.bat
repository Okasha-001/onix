@echo off
rem ============================================================
rem  ONIX — double-click launcher (no commands needed)
rem  Uses the project venv if present, otherwise the system Python.
rem ============================================================
cd /d "%~dp0"

set "PY=python"
if exist "venv\Scripts\pythonw.exe" set "PY=venv\Scripts\pythonw.exe"
if exist "venv\Scripts\python.exe"  if not exist "venv\Scripts\pythonw.exe" set "PY=venv\Scripts\python.exe"

rem pythonw = GUI without a console window; fall back to python on error
if /i "%PY:~-11%"=="pythonw.exe" (
    start "" "%PY%" main.py
    exit /b 0
)

"%PY%" main.py
if errorlevel 1 (
    echo.
    echo ONIX failed to start — see the error above.
    pause
)
