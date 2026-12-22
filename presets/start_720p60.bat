@echo off
setlocal enabledelayedexpansion
title SmoothMirror - 720p @ 60 FPS (Balanced Default)

:: Zero-overhead pure-CMD USB launcher for scrcpy v5.1+
:: Resolve scrcpy.exe dynamically relative to this script (%~dp0)
set "SCRCPY_EXE="
if exist "%~dp0..\vendor\scrcpy\scrcpy.exe" set "SCRCPY_EXE=%~dp0..\vendor\scrcpy\scrcpy.exe"
if not defined SCRCPY_EXE if exist "%~dp0..\scrcpy\scrcpy.exe" set "SCRCPY_EXE=%~dp0..\scrcpy\scrcpy.exe"
if not defined SCRCPY_EXE if exist "%~dp0..\scrcpy.exe" set "SCRCPY_EXE=%~dp0..\scrcpy.exe"
if not defined SCRCPY_EXE if exist "%~dp0..\vendor\scrcpy\scrcpy.exe" set "SCRCPY_EXE=%~dp0..\vendor\scrcpy\scrcpy.exe"
if not defined SCRCPY_EXE (
    for %%I in (scrcpy.exe) do set "SCRCPY_EXE=%%~$PATH:I"
)

if not defined SCRCPY_EXE (
    echo [ERROR] scrcpy.exe not found.
    echo Download official scrcpy v5.1+ from: https://github.com/Genymobile/scrcpy/releases
    pause
    exit /b 1
)

:: Enforce single ADB binary rule (use scrcpy's bundled adb.exe)
for %%D in ("%SCRCPY_EXE%") do set "SCRCPY_DIR=%%~dpD"
if exist "%SCRCPY_DIR%adb.exe" set "ADB=%SCRCPY_DIR%adb.exe"

pushd "%~dp0.." >nul
"%SCRCPY_EXE%" -d --max-size=1280 --max-fps=60 --video-bit-rate=8M --video-codec=h264 --hwdec=auto --video-buffer=33 --stay-awake --print-fps "--window-title=SmoothMirror - USB (720p60)"
set "EXIT_CODE=%ERRORLEVEL%"
popd >nul

if not "%EXIT_CODE%"=="0" (
    echo.
    echo [SmoothMirror] scrcpy exited with code %EXIT_CODE%.
    echo Check USB debugging / RSA prompt / Xiaomi Security settings.
    pause
)
exit /b %EXIT_CODE%
