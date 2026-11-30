@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 launcher.py %*
) else (
    python launcher.py %*
)
if errorlevel 1 (
    echo.
    echo Install Python 3.10 or newer from https://www.python.org/downloads/
    echo Then extract the ZIP and run this file again.
    pause
)
