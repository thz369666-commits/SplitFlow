@echo off
setlocal
cd /d "%~dp0"
set "PYTHONPATH=%CD%\src;%PYTHONPATH%"
set "MPLCONFIGDIR=%CD%\.mpl-cache"
set "PYTHONIOENCODING=utf-8"
if exist ".venv\Scripts\python.exe" (
    set "PY=.venv\Scripts\python.exe"
) else (
    set "PY=python"
)
echo Starting SplitFlow...
"%PY%" -m pdfsplit %*
if errorlevel 1 pause
