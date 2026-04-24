---
name: sentience-builder
description: Building Sentience desktop-class AI application. Must read this SKILL.md before any coding, and MUST follow all rules exactly. Applies to ALL files: Python, JS, HTML, shell scripts, configs.
metadata:
  author: man44.zo.computer
  version: 1.0.0
  triggers: sentience, new project, build, coding
compliance: All Python files must pass syntax check before commit. All JS/HTML files must be valid. No exceptions.
---

# Sentience Builder — CODING RULES

## MANDATORY RULES (NEVER SKIP)

### Before ANY File Edit:
1. Run `python3 -c "import ast; ast.parse(open('file').read())"` for Python
2. Check imports — no missing modules, no circular deps
3. Check for unclosed brackets/parens: `()`, `[]`, `{}`
4. Verify file has ALL required init files: `__init__.py` for every Python package
5. Test the file in isolation before committing

### Before ANY Git Commit:
1. `python3 -c "import ast; ast.parse(open('file').read())"` on EVERY changed .py file
2. Check imports with: `python3 -c "import sys; sys.path.insert(0,'src'); import module_name"`
3. Run: `find . -name "*.py" -exec python3 -c "import ast; ast.parse(open('{}').read())" \;`
4. Fix ALL errors before pushing
5. If pushing to GitHub, use: `git config user.email "amansachan92905@gmail.com" && git config user.name "Aman Sachan"`

### Import Rules:
- Always use relative imports within packages: `from .module_name import func`
- NEVER use `from email.client import` — email is a Python stdlib module (shadowing = CRASH on Windows)
- Every `__init__.py` must explicitly export: `from .module import *` or list `__all__`
- If a module crashes, check if its folder name shadows a stdlib module (email, os, sys, etc.)
- For optional imports, always have a fallback: `try: ... except: ... = None`

### Windows Compatibility:
- NEVER use forward slashes in Windows path operations — use `Path` from pathlib
- Use `Path.home()` for user dirs — works on Windows/Linux/Mac
- Config dirs: `Path.home() / ".sentience"` — always works
- Batch files: use `setlocal enabledelayedexpansion` and `%VAR%` syntax
- PyInstaller: include pip installation IN the .bat file, don't assume pre-installed

### Syntax Rules:
- Never use bare `try:` without `except Exception as e:` or specific exception
- Always handle: `AttributeError`, `ImportError`, `KeyError`, `IndexError`, `TypeError`
- All functions need type hints: `def func(arg: str) -> Dict:`
- All classes need docstrings
- No hardcoded paths — use `Path(__file__).parent` or environment variables

### Error Handling:
- Functions return `Dict` with `success: bool` and `error: str` or `result: Any`
- Never swallow exceptions silently — always log or return error
- Validate ALL inputs before processing
- Handle empty lists, None values, wrong types, out-of-range

### PySide6/Qt Rules:
- All widgets must have parent in constructor: `QWidget(parent=None)`
- Use `setContentsMargins(0, 0, 0, 0)` on layouts to remove padding
- Run with `QT_QPA_PLATFORM=offscreen python3 main.py` for headless testing
- GUI must work headless — wrap all Qt calls in `if QApplication.instance() is None: QApplication(sys.argv)`

### Testing Required Before Push:
```
1. Python syntax check on ALL .py files
2. Import check on ALL modules
3. Check for missing __init__.py files
4. Check for stdlib name conflicts (email, os, sys, etc.)
5. Check for unclosed brackets
6. Run full import test on entire src/
7. Verify no hardcoded paths
8. Run edge case tests on core engines (memory, compression)
```

## Project Structure (MUST FOLLOW):

```
project/
├── src/
│   ├── __init__.py
│   ├── main.py              # Entry point — must work standalone
│   ├── module/
│   │   ├── __init__.py      # MUST export everything
│   │   └── file.py
│   └── subpackage/
│       ├── __init__.py
│       └── file.py
├── skills/
│   └── sentience-builder/
│       └── SKILL.md
├── tests/
│   ├── test_module.py
│   └── test_imports.py
├── requirements.txt
├── README.md
└── setup.py
```

## Push Protocol:
1. Run ALL checks above
2. Fix ALL errors
3. `git add -A`
4. `git commit -m "descriptive message"`
5. `git push origin main`

## Emergency Rollback:
If code breaks after push: `git revert HEAD` immediately.

## File Naming:
- Python: `snake_case.py`
- JavaScript: `camelCase.js`
- HTML: `kebab-case.html`
- Tests: `test_*.py`
- Skills: `kebab-case/SKILL.md`