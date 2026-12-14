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
echo [1/3] Building the portable folder ...
"%PY%" -m PyInstaller --noconfirm --onedir --windowed --name SplitFlow ^
    --icon "%CD%\packaging\app.ico" ^
    --version-file "%CD%\packaging\version_info.txt" ^
    --collect-all pypdfium2_raw --collect-data pypdfium2 --copy-metadata pypdfium2 ^
    --paths "%CD%\src" ^
    --distpath "%CD%\dist_onedir" ^
    --workpath "%CD%\build\pyi_dir" ^
    --specpath "%CD%\build" ^
    --exclude-module tkinter --exclude-module pandas --exclude-module openpyxl ^
    --exclude-module docx --exclude-module pptx --exclude-module lxml --exclude-module reportlab ^
    --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick ^
    "packaging\launcher.py"
if errorlevel 1 goto fail

echo [2/3] Packing dist\SplitFlow-win64.zip ...
if not exist "dist" mkdir "dist"
powershell -NoProfile -Command "Compress-Archive -Path 'dist_onedir\SplitFlow' -DestinationPath 'dist\SplitFlow-win64.zip' -Force"
if errorlevel 1 goto fail

echo [3/3] Done.
echo    Portable folder : dist_onedir\SplitFlow\SplitFlow.exe
echo    Deliverable zip : dist\SplitFlow-win64.zip
pause
exit /b 0

:fail
echo Build failed.
pause
exit /b 1
