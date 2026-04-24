#!/usr/bin/env python3
"""Sentience v3 — One-shot builder"""
import sys, os, subprocess, zipfile, shutil

APP_DIR = "/home/workspace/Projects/Sentience-v2/sentience"
BUILD_DIR = "/home/workspace/Projects/Sentience-v3"
ZIP_PATH = "/home/workspace/Sentience-v3-Full.zip"

def make_zip(src, dst):
    if os.path.exists(dst): os.remove(dst)
    zf = zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED)
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in {'.git','__pycache__','node_modules','.venv','venv','build','dist','.github'}]
        for f in files:
            fp = os.path.join(root, f)
            zf.write(fp, os.path.relpath(fp, src))
    zf.close()
    print(f"  ✓ Created {dst} ({os.path.getsize(dst)/1024/1024:.1f} MB)")

def main():
    print("=== Building Sentience v3 ===\n")

    # 1. Test all imports
    print("[1] Testing imports...")
    os.chdir(APP_DIR)
    sys.path.insert(0, os.path.join(APP_DIR, "src"))
    try:
        from browser.automation import execute_browser_tool
        from skills.registry import execute_skill_tool
        from memory.engine import get_memory_engine
        from compression.engine import get_context_builder
        from voice.controller import execute_voice_tool
        from email_agent.client import execute_email_tool
        from hosting.server import HostingServer
        print("  ✓ All imports OK")
    except Exception as e:
        print(f"  ✗ Import error: {e}")
        sys.exit(1)

    # 2. Check main.py syntax
    print("\n[2] Checking main.py...")
    r = subprocess.run(["python3", "-m", "py_compile", "src/main.py"], capture_output=True, text=True)
    if r.returncode != 0:
        print(f"  ✗ Syntax error:\n{r.stderr[-300:]}")
        sys.exit(1)
    print("  ✓ main.py OK")

    # 3. Build EXE
    print("\n[3] Building Windows EXE...")
    os.chdir(BUILD_DIR)
    if os.path.exists("build"): shutil.rmtree("build")
    if os.path.exists("dist"): shutil.rmtree("dist")

    # Copy app entry point to BUILD_DIR so pyinstaller finds it
    app_src = os.path.join(BUILD_DIR, "sentience_app.py")
    app_dst = os.path.join(BUILD_DIR, "sentience_app.py")

    r = subprocess.run(
        ["pyinstaller", "sentience_app.spec", "--clean", "--noconfirm"],
        capture_output=True, text=True, cwd=BUILD_DIR
    )
    if r.returncode != 0:
        print(f"  ⚠ PyInstaller:\n{r.stderr[-2000:]}")
    else:
        print("  ✓ EXE built")

    # 4. Create release package
    print("\n[4] Creating release package...")
    release_dir = os.path.join(BUILD_DIR, "release")
    if os.path.exists(release_dir): shutil.rmtree(release_dir)
    os.makedirs(release_dir)

    exe_src = os.path.join(BUILD_DIR, "dist", "Sentience")
    if os.path.exists(exe_src):
        shutil.copytree(exe_src, os.path.join(release_dir, "Sentience"))
        print("  ✓ Copied EXE folder")

    shutil.copytree(os.path.join(APP_DIR, "src"), os.path.join(release_dir, "src"))
    shutil.copytree(os.path.join(APP_DIR, "src", "skills"), os.path.join(release_dir, "skills"))
    shutil.copy(os.path.join(BUILD_DIR, "README.md"), os.path.join(release_dir, "README.md"))
    shutil.copy(os.path.join(BUILD_DIR, "requirements.txt"), os.path.join(release_dir, "requirements.txt"))
    shutil.copy(os.path.join(BUILD_DIR, "install.bat"), os.path.join(release_dir, "install.bat"))
    shutil.copy(os.path.join(BUILD_DIR, "run.bat"), os.path.join(release_dir, "run.bat"))
    shutil.copy(os.path.join(BUILD_DIR, "sentience_app.py"), os.path.join(release_dir, "sentience_app.py"))
    shutil.copy(os.path.join(BUILD_DIR, "sentience_app.spec"), os.path.join(release_dir, "sentience_app.spec"))

    make_zip(release_dir, ZIP_PATH)

    # 5. Git push
    print("\n[5] Pushing to GitHub...")
    os.chdir(BUILD_DIR)
    subprocess.run(["git", "add", "-A"], capture_output=True)
    subprocess.run(["git", "commit", "-m", "v3.0 - full build"], capture_output=True)
    r = subprocess.run(["git", "push", "-u", "origin", "main"], capture_output=True, text=True)
    if r.returncode == 0:
        print("  ✓ Pushed to GitHub")
    else:
        print(f"  ⚠ Git: {r.stderr[-200:]}")

    print("\n=== DONE ===")
    print(f"  ZIP: {ZIP_PATH}")

if __name__ == "__main__":
    main()