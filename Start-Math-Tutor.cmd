@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" goto missing
if not exist "frontend\dist\index.html" goto missing
".venv\Scripts\python.exe" -E -s -B -m backend
if errorlevel 1 pause
exit /b
:missing
echo Please complete setup in README.md first.
pause
exit /b 1
