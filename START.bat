@echo off
cd /d "%~dp0"
if not exist "electron_ui\node_modules\electron\dist\electron.exe" (
    echo First-time setup: installing Electron UI and Python environment...
    call "%~dp0INSTALL_CLIENT.bat"
    exit /b %errorlevel%
)
if not exist ".venv\Scripts\python.exe" (
    echo Repairing Python environment for this PC...
    call "%~dp0INSTALL_CLIENT.bat"
    exit /b %errorlevel%
)
start "" "electron_ui\node_modules\electron\dist\electron.exe" "electron_ui"
exit /b 0
