@echo off
title QBrain Facebook Web Create - Client Setup
cd /d "%~dp0"
echo Setting up Python environment and dependencies...
python -m venv .venv
if errorlevel 1 (
    echo Error: Python 3.10+ not found! Please install Python and try again.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\pip.exe" install -r requirements.txt
echo.
echo Setup complete! Launching QBrain Facebook Web Create...
start "" ".venv\Scripts\pythonw.exe" main.py
exit /b 0
