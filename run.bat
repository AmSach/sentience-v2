@echo off
setlocal

echo ======================================
echo   Sentience v3 - Launcher
echo ======================================
echo.

:: Detect Python
python --version 2>nul >nul
if %errorlevel% neq 0 (
    where python3 >nul 2>&1
    if %errorlevel% neq 0 (
        echo [ERROR] Python not found. Run install.bat first.
        pause
        exit /b 1
    )
    set PYCMD=python3
) else (
    set PYCMD=python
)

:: Try EXE first, fall back to Python
set EXE_DIR=%~dp0Sentience
if exist "%EXE_DIR%\Sentience.exe" (
    echo Starting Sentience EXE...
    cd /d "%EXE_DIR%"
    Sentience.exe
) else (
    echo Starting with Python (%PYCMD%)...
    cd /d "%~dp0"
    %PYCMD% sentience_app.py
)

if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Failed to start.
    echo.
    echo If EXE fails, try Python directly:
    echo   %PYCMD% sentience_app.py
    echo.
    echo If Python fails, reinstall:
    echo   install.bat
    pause
)