@echo off
setlocal EnableDelayedExpansion
title Sentience Installer

echo.
echo  ███████╗███████╗███╗   ██╗████████╗██╗███████╗███╗   ██╗ ██████╗███████╗
echo  ██╔════╝██╔════╝████╗  ██║╚══██╔══╝██║██╔════╝████╗  ██║██╔════╝██╔════╝
echo  ███████╗█████╗  ██╔██╗ ██║   ██║   ██║█████╗  ██╔██╗ ██║██║     █████╗  
echo  ╚════██║██╔══╝  ██║╚██╗██║   ██║   ██║██╔══╝  ██║╚██╗██║██║     ██╔══╝  
echo  ███████║███████╗██║ ╚████║   ██║   ██║███████╗██║ ╚████║╚██████╗███████╗
echo  ╚══════╝╚══════╝╚═╝  ╚═══╝   ╚═╝   ╚═╝╚══════╝╚═╝  ╚═══╝ ╚═════╝╚══════╝
echo.
echo  Local AI Computer — One-click installer
echo  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
echo.

:: ── Check Python ──────────────────────────────
echo [1/6] Checking Python installation...
where python >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo  Python not found. Downloading Python 3.11...
    echo.
    :: Download Python 3.11 embeddable package
    curl -L -o python_installer.exe "https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe"
    if %ERRORLEVEL% neq 0 (
        echo  ERROR: Could not download Python. Please install manually from python.org
        pause
        exit /b 1
    )
    echo  Installing Python 3.11...
    python_installer.exe /quiet InstallAllUsers=0 PrependPath=1 Include_pip=1
    del python_installer.exe
    
    :: Refresh PATH
    call refreshenv 2>nul
    where python >nul 2>&1
    if %ERRORLEVEL% neq 0 (
        echo  ERROR: Python installation failed. Please restart and try again.
        pause
        exit /b 1
    )
)

for /f "tokens=*" %%i in ('python --version 2^>^&1') do set PYVER=%%i
echo  Found: %PYVER%

:: ── Create virtual environment ────────────────
echo.
echo [2/6] Creating virtual environment...
if not exist "venv" (
    python -m venv venv
)
call venv\Scripts\activate.bat

:: ── Upgrade pip ───────────────────────────────
echo.
echo [3/6] Upgrading pip...
python -m pip install --upgrade pip --quiet

:: ── Install dependencies ──────────────────────
echo.
echo [4/6] Installing dependencies (this may take a few minutes)...
pip install PySide6 requests python-dotenv pyttsx3 SpeechRecognition --quiet
if %ERRORLEVEL% neq 0 (
    echo  ERROR: Failed to install dependencies.
    pause
    exit /b 1
)

:: ── Install Playwright ────────────────────────
echo.
echo [5/6] Installing browser automation (Playwright)...
pip install playwright --quiet
playwright install chromium --with-deps
if %ERRORLEVEL% neq 0 (
    echo  WARNING: Playwright installation failed. Browser features disabled.
    echo  You can run: playwright install chromium  later.
)

:: ── Create launcher ───────────────────────────
echo.
echo [6/6] Creating launcher...
(
echo @echo off
echo cd /d "%~dp0"
echo call venv\Scripts\activate.bat
echo python src\main.py
echo pause
) > Run-Sentience.bat

:: Create desktop shortcut
powershell -Command "$ws = New-Object -ComObject WScript.Shell; $s = $ws.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\Sentience.lnk'); $s.TargetPath = '%~dp0Run-Sentience.bat'; $s.WorkingDirectory = '%~dp0'; $s.Description = 'Sentience AI Computer'; $s.Save()" 2>nul

echo.
echo  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
echo  ✓ Installation complete!
echo.
echo  To run Sentience:
echo    • Double-click "Sentience" on your Desktop
echo    • Or run: Run-Sentience.bat
echo.
echo  First time? Get a free API key at:
echo    • Groq (fastest): console.groq.com
echo    • OpenAI: platform.openai.com
echo    • Free local: install Ollama from ollama.com
echo.
echo  Press any key to launch Sentience now...
pause >nul

call Run-Sentience.bat
