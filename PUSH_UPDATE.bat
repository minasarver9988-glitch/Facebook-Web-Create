@echo off
title Push Update to GitHub
cd /d "%~dp0"
echo Current version in version.json:
type version.json
echo.
set /p NEWVER=Enter new version (e.g. 1.0.1) or press Enter to keep current: 
if not "%NEWVER%"=="" (
    ".venv\Scripts\python.exe" -c "import json; p='version.json'; d=json.load(open(p,encoding='utf-8')); d['version']='%NEWVER%'; json.dump(d,open(p,'w',encoding='utf-8'),indent=2)"
)
git add -A
git commit -m "Release update"
git push origin main
echo.
echo Update pushed to GitHub! Clients will auto-update & restart on launch or click.
pause
