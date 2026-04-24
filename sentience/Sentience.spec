# -*- mode: python ; coding: utf-8 -*-
"""
Sentience.spec — PyInstaller build configuration
Build: pyinstaller Sentience.spec

Tips for Windows:
  pip install pyinstaller
  pyinstaller Sentience.spec
  # Output: dist/Sentience/Sentience.exe (one-folder, faster startup)
  # or use --onefile for single exe (slower startup due to extraction)
"""

import sys
from pathlib import Path

block_cipher = None

# Collect all src modules
src_path = str(Path('src').resolve())

a = Analysis(
    ['src/main.py'],
    pathex=[src_path],
    binaries=[],
    datas=[
        # Include any assets if present
        ('assets', 'assets') if Path('assets').exists() else ('src', 'src_placeholder'),
    ],
    hiddenimports=[
        'PySide6.QtCore',
        'PySide6.QtGui', 
        'PySide6.QtWidgets',
        'PySide6.QtNetwork',
        'requests',
        'sqlite3',
        'json',
        'pathlib',
        're',
        'threading',
        'asyncio',
        'hashlib',
        # Optional — if installed
        'speech_recognition',
        'pyttsx3',
        'playwright',
        'playwright.async_api',
        'dotenv',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'matplotlib', 'numpy', 'pandas', 'scipy',
        'IPython', 'jupyter', 'notebook',
        'tkinter', 'wx',
        'PyQt5', 'PyQt6',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Sentience',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,          # No console window
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='assets/icon.ico' if Path('assets/icon.ico').exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Sentience',
)
