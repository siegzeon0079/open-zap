@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo ============================================================
echo  TIA Portal V18 Openness - USB Batch Inspector ^& Exporter
echo  Folder: %~dp0
echo ============================================================
echo.

if not exist "%~dp0tia_v18_inspect_export.ps1" (
    echo [ERROR] tia_v18_inspect_export.ps1 not found next to this .bat file!
    pause
    exit /b 1
)

whoami /groups | findstr /i "Siemens TIA Openness" >nul 2>&1
if errorlevel 1 (
    echo [WARNING] Current Windows user does NOT appear in group "Siemens TIA Openness".
    echo           Openness will likely fail until you add this user and sign out/back in:
    echo           net localgroup "Siemens TIA Openness" "%USERNAME%" /add
    echo.
)

set "FOUND=0"

for %%F in (*.zap18) do (
    set "FOUND=1"
    echo ------------------------------------------------------------
    echo Processing archive: %%~nxF
    echo Output:             %~dp0exports\%%~nF
    echo Approve the TIA Portal Openness firewall popup if prompted.
    echo ------------------------------------------------------------
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tia_v18_inspect_export.ps1" -ZapPath "%%~fF" -OutDir "%~dp0exports\%%~nF"
    if errorlevel 1 (
        echo [FAILED] %%~nxF exited with error.
    ) else (
        echo [OK] Exported %%~nxF to exports\%%~nF
    )
    echo.
)

for /D %%D in (*) do (
    if /I not "%%~nxD"=="exports" (
        for %%P in ("%%~fD\*.ap18") do (
            set "FOUND=1"
            echo ------------------------------------------------------------
            echo Processing project folder: %%~nxD ^(%%~nxP^)
            echo Output:                    %~dp0exports\%%~nP
            echo Approve the TIA Portal Openness firewall popup if prompted.
            echo ------------------------------------------------------------
            powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tia_v18_inspect_export.ps1" -ProjectPath "%%~fP" -OutDir "%~dp0exports\%%~nP"
            if errorlevel 1 (
                echo [FAILED] %%~nxP exited with error.
            ) else (
                echo [OK] Exported %%~nxP to exports\%%~nP
            )
            echo.
        )
    )
)

if "%FOUND%"=="0" (
    echo [INFO] No *.zap18 archives or TIA Portal project folders ^(.ap18^) found in %~dp0
    echo        Drop .zap18 files or project folders next to this script and run again.
)

echo ============================================================
echo Done. Check the "exports" folder on this USB drive.
echo ============================================================
pause
