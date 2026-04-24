#!/usr/bin/env python3
"""
Sentience v3.0 — Local AI Computer
App entry point. Handles both dev mode and PyInstaller EXE mode.
"""
import sys
import os
from pathlib import Path

# When bundled by PyInstaller, sys._MEIPASS is the tmp dir where bundled files live
if getattr(sys, 'frozen', False):
    BASE_DIR = Path(sys._MEIPASS)
else:
    BASE_DIR = Path(__file__).parent

# main.py lives in src/ which is sibling to this file in dev,
# or in BASE_DIR/src when bundled
src_path = BASE_DIR / "src"
if not src_path.exists():
    src_path = BASE_DIR  # fallback

sys.path.insert(0, str(src_path))

# Change working directory to BASE_DIR so relative paths (workspace, downloads) work
os.chdir(BASE_DIR)

# Import and run the actual app
from main import main as app_main

if __name__ == "__main__":
    app_main()