@echo off
setlocal
cd /d "%~dp0.."
set "PYTHONPATH=%CD%\src"
set "MPLCONFIGDIR=%CD%\.mpl-cache"
if exist ".venv\Scripts\python.exe" (
    set "PY=.venv\Scripts\python.exe"
) else (
    set "PY=python"
)
echo Building a SINGLE FILE executable ...
echo (one file, but it unpacks itself into %%TEMP%% on every start, so start-up takes a few seconds)
"%PY%" -m PyInstaller --noconfirm --clean --onefile --windowed --name SplitFlow_single ^
    --icon "%CD%\packaging\app.ico" ^
    --version-file "%CD%\packaging\version_info.txt" ^
    --collect-all pypdfium2_raw --collect-data pypdfium2 --copy-metadata pypdfium2 ^
    --paths "%CD%\src" ^
    --distpath "%CD%\dist_single" ^
    --workpath "%CD%\build\pyi_single" ^
    --specpath "%CD%\build" ^
    --exclude-module tkinter --exclude-module pandas --exclude-module openpyxl ^
    --exclude-module docx --exclude-module pptx --exclude-module lxml --exclude-module reportlab ^
    --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick ^
    "packaging\launcher.py"
if errorlevel 1 (
    echo Build failed.
    pause
    exit /b 1
)
echo.
echo Done: dist_single\SplitFlow_single.exe
pause
