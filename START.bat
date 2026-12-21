@echo off
cd /d "%~dp0"
if not exist "electron_ui\node_modules\electron\dist\electron.exe" (
    echo First-time setup: installing Electron UI and Python environment...
    call "%~dp0INSTALL_CLIENT.bat"
    exit /b %errorlevel%
)
".venv\Scripts\python.exe" -c "import selenium" >nul 2>&1
if errorlevel 1 (
    echo Repairing Python environment for this PC...
    if exist ".venv" rmdir /s /q ".venv"
    call "%~dp0INSTALL_CLIENT.bat"
    exit /b %errorlevel%
)
start "" "electron_ui\node_modules\electron\dist\electron.exe" "electron_ui"
exit /b 0
