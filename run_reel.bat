@echo off
setlocal
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
    echo ERROR: Project virtual environment not found at "%~dp0venv".
    echo Create it with: py -m venv venv
    pause
    exit /b 1
)
"venv\Scripts\python.exe" "auto_reel.py"
if errorlevel 1 echo Reel rendering failed. Check the error above.
pause