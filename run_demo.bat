@echo off
REM ONIX one-click demo (double-click me on Windows).
REM Optional args:  run_demo.bat username dang   |   run_demo.bat email x@y.com
cd /d "%~dp0"
python demo.py %*
echo.
pause
