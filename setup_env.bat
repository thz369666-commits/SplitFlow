@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
    echo Python launcher "py" not found. Install Python 3.10+ from python.org first.
    pause
    exit /b 1
)
if not exist ".venv" (
    py -3 -m venv .venv
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
echo.
echo Environment ready. Start the application with run_app.bat
pause
