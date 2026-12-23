@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo ============================================================
echo  TIA Portal Offline Extractor (No TIA Portal Required)
echo  Folder: %~dp0
echo ============================================================
echo.

if not exist "%~dp0tia_offline_extract.py" (
    echo [ERROR] tia_offline_extract.py not found next to this .bat file!
    pause
    exit /b 1
)

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3 not found in PATH. Install Python 3 or run: py tia_offline_extract.py
    pause
    exit /b 1
)

if not "%~1"=="" (
    python "%~dp0tia_offline_extract.py" %* --out "%~dp0offline_exports"
    echo.
    pause
    exit /b %ERRORLEVEL%
)

set "FOUND=0"
for %%F in (*.zap* *.zip) do (
    if /I not "%%~nxF"=="tia_portal_tools_bundle.zip" if /I not "%%~nxF"=="tia_v18_usb_exporter.zip" (
        set "FOUND=1"
        python "%~dp0tia_offline_extract.py" "%%~fF" --out "%~dp0offline_exports"
        echo.
    )
)

for /D %%D in (*) do (
    if /I not "%%~nxD"=="offline_exports" if /I not "%%~nxD"=="exports" (
        if exist "%%~fD\System\PEData.plf" (
            set "FOUND=1"
            python "%~dp0tia_offline_extract.py" "%%~fD" --out "%~dp0offline_exports"
            echo.
        )
    )
)

if "%FOUND%"=="0" (
    echo [INFO] No .zap*, .zip, or TIA project folders found in %~dp0
    echo        Drop archives next to this .bat file or drag-and-drop them onto it.
)

echo ============================================================
echo Done. Check the "offline_exports" folder.
echo ============================================================
pause
