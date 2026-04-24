@echo off
setlocal

echo ======================================
echo   Sentience v3 - Auto Installer
echo ======================================
echo.

:: Detect Python
python --version 2>nul >nul
if %errorlevel% neq 0 (
    where python3 >nul 2>&1
    if %errorlevel% neq 0 (
        echo [ERROR] Python not found.
        echo Download from: https://python.org/downloads
        pause
        exit /b 1
    )
    set PYCMD=python3
) else (
    set PYCMD=python
)

echo [1/5] Upgrading pip...
%PYCMD% -m pip install --upgrade pip >nul 2>&1

echo [2/5] Installing core dependencies...
%PYCMD% -m pip install PySide6 requests python-dotenv pyperclip apscheduler >nul 2>&1

echo [3/5] Installing optional dependencies...
%PYCMD% -m pip install playwright sounddevice SpeechRecognition pyttsx3 2>nul
echo    (voice/browser features optional - continue if these fail)

echo [4/5] Installing Playwright browsers...
%PYCMD% -m playwright install chromium 2>nul >nul
echo    (headless browser - may prompt for download permissions)

echo [5/5] Installing PyInstaller...
%PYCMD% -m pip install pyinstaller >nul 2>&1

echo.
echo ======================================
echo   INSTALLATION COMPLETE
echo ======================================
echo.
echo Next steps:
echo   1. Run: install.bat  (second time only)
echo   2. Get your API key at https://console.groq.com
echo   3. Edit settings in the app
echo   4. Run: run.bat
echo.
pause