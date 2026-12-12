@echo off
setlocal
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo ERROR: Project virtual environment not found at "%~dp0venv".
    echo Create it with: py -m venv venv
    pause
    exit /b 1
)

curl.exe --silent --fail --max-time 2 "http://127.0.0.1:7860/" >nul 2>nul
if not errorlevel 1 (
    start "" "http://localhost:7860/"
    exit /b 0
)

tasklist /FI "IMAGENAME eq ollama.exe" 2>NUL | find /I "ollama.exe" >NUL
if errorlevel 1 start "" /B ollama serve
timeout /t 2 /nobreak >NUL
"venv\Scripts\python.exe" "app.py"
if errorlevel 1 echo AutoReel AI Studio failed to start. Check the error above.
pause
