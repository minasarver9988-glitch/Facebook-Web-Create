@echo off
title QBrain Facebook Web Create - Client Setup
cd /d "%~dp0"
echo Checking Python 3.10+ and Node.js...

set "PY_CMD="
python --version >nul 2>&1
if not errorlevel 1 set "PY_CMD=python"
if "%PY_CMD%"=="" (
    py -3 --version >nul 2>&1
    if not errorlevel 1 set "PY_CMD=py -3"
)
if "%PY_CMD%"=="" (
    echo Python not found. Installing Python 3.12 automatically via winget...
    winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
    set "PATH=%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%PATH%"
    python --version >nul 2>&1
    if not errorlevel 1 set "PY_CMD=python"
)
if "%PY_CMD%"=="" (
    echo Error: Please install Python 3.10+ manually and check "Add Python to PATH".
    pause
    exit /b 1
)

node --version >nul 2>&1
if errorlevel 1 (
    echo Node.js not found. Installing Node.js LTS automatically via winget...
    winget install -e --id OpenJS.NodeJS.LTS --silent --accept-package-agreements --accept-source-agreements
    set "PATH=%ProgramFiles%\nodejs;%PATH%"
)

if exist ".venv" (
    ".venv\Scripts\python.exe" -c "import sys" >nul 2>&1
    if errorlevel 1 rmdir /s /q ".venv"
)
if not exist ".venv\Scripts\python.exe" (
    %PY_CMD% -m venv .venv
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\pip.exe" install -r requirements.txt

if not exist "electron_ui\package.json" (
    echo Error: "electron_ui" folder is missing! Please re-extract the full ZIP file.
    pause
    exit /b 1
)
if not exist "electron_ui\node_modules\electron\dist\electron.exe" (
    echo Installing Electron UI dependencies...
    pushd "%~dp0electron_ui"
    if exist "node_modules" rmdir /s /q "node_modules"
    call npm install --no-audit --no-fund --ignore-scripts=false
    if not exist "node_modules\electron\dist\electron.exe" (
        if exist "node_modules\electron\install.js" node node_modules\electron\install.js
    )
    popd
)

if not exist "electron_ui\node_modules\electron\dist\electron.exe" (
    echo Error: Electron UI installation failed! Check internet/Node.js and try again.
    pause
    exit /b 1
)

echo.
echo Setup complete! Launching QBrain Facebook Web Create...
start "" "electron_ui\node_modules\electron\dist\electron.exe" "electron_ui"
exit /b 0
