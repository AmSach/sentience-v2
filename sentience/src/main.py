#!/usr/bin/env python3
"""
Sentience — Local AI Computer
Cursor + Zo + Claude Code + Jarvis in one desktop app.

Architecture:
  • PySide6 GUI (dark theme, VS Code-inspired layout)
  • Multi-provider AI: Groq, OpenAI, Anthropic, Ollama
  • SSE streaming responses
  • SQLite memory engine with RAG
  • Context compression (fits any model's context window)
  • Browser automation (Playwright)
  • Skills system (pluggable, hot-reload)
  • Syntax-highlighted code editor
  • Integrated terminal panel (QProcess)
  • File browser with preview
  • BYOK settings
  • System tray + hotkey activation
"""

import sys
import os
import json
import re
import subprocess
import threading
import asyncio
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any

# ── Qt ───────────────────────────────────────
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QSplitter, QTextEdit, QLineEdit, QPushButton, QLabel, QListWidget,
    QListWidgetItem, QTreeWidget, QTreeWidgetItem, QTabWidget, QPlainTextEdit,
    QComboBox, QSpinBox, QCheckBox, QGroupBox, QFormLayout, QMessageBox,
    QFileDialog, QStatusBar, QToolBar, QMenuBar, QMenu, QProgressBar,
    QSystemTrayIcon, QSizePolicy, QDialog, QDialogButtonBox, QScrollArea,
    QFrame, QSplitterHandle, QInputDialog, QStackedWidget, QToolButton,
    QTextBrowser,
)
from PySide6.QtCore import (
    Qt, QTimer, QThread, Signal, QProcess, QSize, QUrl, QPropertyAnimation,
    QEasingCurve, QRect,
)
from PySide6.QtGui import (
    QFont, QIcon, QColor, QSyntaxHighlighter, QTextCharFormat,
    QAction, QKeySequence, QDesktopServices, QPalette, QTextCursor,
    QPixmap, QPainter, QLinearGradient, QBrush, QFontDatabase,
)

# ── Third-party ──────────────────────────────
try:
    import requests
except ImportError:
    print("ERROR: requests not installed. Run: pip install requests")
    sys.exit(1)

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# ── Internal modules ─────────────────────────
sys.path.insert(0, str(Path(__file__).parent))

from browser.automation import BROWSER_TOOLS, execute_browser_tool, PLAYWRIGHT_AVAILABLE
from skills.registry import SKILL_TOOLS, get_skill_registry, execute_skill_tool
from memory.engine import get_memory_engine
from compression.engine import get_context_builder

# Voice — optional
try:
    from voice.controller import VOICE_TOOLS, get_voice_controller, execute_voice_tool
    VOICE_AVAILABLE = True
except Exception:
    VOICE_AVAILABLE = False
    VOICE_TOOLS = []
    def execute_voice_tool(n, a): return {"success": False, "error": "Voice not available"}

# Email — optional
try:
    from email_agent.client import EMAIL_TOOLS, init_email, execute_email_tool
    EMAIL_AVAILABLE = True
except Exception:
    EMAIL_AVAILABLE = False
    EMAIL_TOOLS = []
    def execute_email_tool(n, a): return {"success": False, "error": "Email not available"}

# ═══════════════════════════════════════════════
# CONFIG
# ═══════════════════════════════════════════════
APP_VERSION = "2.0.0"
CONFIG_DIR  = Path.home() / ".sentience"
CONFIG_DIR.mkdir(exist_ok=True)
DB_PATH      = CONFIG_DIR / "memory.db"
SETTINGS_PATH = CONFIG_DIR / "settings.json"
SKILLS_DIR   = CONFIG_DIR / "skills"
SKILLS_DIR.mkdir(exist_ok=True)

DEFAULT_SETTINGS: Dict[str, Any] = {
    "provider":       "groq",
    "model":          "llama-3.3-70b-versatile",
    "api_key":        "",
    "workspace":      str(Path.home()),
    "theme":          "dark",
    "font_size":      13,
    "max_tokens":     4096,
    "temperature":    0.7,
    "context_tokens": 8000,
    "voice_enabled":  False,
    "browser_headless": True,
    "stream":         True,
    "auto_memory":    True,
    "session_id":     "",
}

PROVIDERS = {
    "groq": {
        "name": "Groq (Free)",
        "base_url": "https://api.groq.com/openai/v1",
        "models": [
            "llama-3.3-70b-versatile",
            "llama-3.1-70b-versatile",
            "llama3-70b-8192",
            "mixtral-8x7b-32768",
            "gemma2-9b-it",
        ],
    },
    "openai": {
        "name": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "models": ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo", "gpt-3.5-turbo"],
    },
    "anthropic": {
        "name": "Anthropic",
        "base_url": "https://api.anthropic.com/v1",
        "models": [
            "claude-opus-4-6",
            "claude-sonnet-4-6",
            "claude-haiku-4-5-20251001",
        ],
    },
    "ollama": {
        "name": "Ollama (Local)",
        "base_url": os.getenv("OLLAMA_HOST", "http://localhost:11434/v1"),
        "models": ["llama3.2", "llama3.1", "codellama", "mistral", "qwen2.5", "deepseek-coder"],
    },
    "custom": {
        "name": "Custom Endpoint",
        "base_url": "",
        "models": ["custom"],
    },
}

SYSTEM_PROMPT = """You are Sentience, an advanced AI assistant running locally on the user's computer.
You have access to powerful tools: file operations, shell execution, browser automation, web search, memory, and skills.
You can read and write files, run commands, search the web, take screenshots, manage notes, and more.

Current workspace: {workspace}
Current time: {time}

Be concise, helpful, and proactive. Use tools when they help. Think step by step for complex tasks.
When writing code, always include error handling. Prefer working solutions over perfect ones."""


# ═══════════════════════════════════════════════
# AI CLIENT — streaming + tool use
# ═══════════════════════════════════════════════
class AIClient:
    def __init__(self, provider: str, model: str, api_key: str = "",
                 base_url_override: str = ""):
        self.provider = provider
        self.model = model
        self.api_key = api_key
        cfg = PROVIDERS.get(provider, PROVIDERS["groq"])
        self.base_url = base_url_override or cfg["base_url"]

    def _headers(self) -> Dict:
        h = {"Content-Type": "application/json"}
        if self.provider == "anthropic":
            h["x-api-key"] = self.api_key
            h["anthropic-version"] = "2023-06-01"
        elif self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        return h

    def chat(self, messages: List[Dict], tools: List[Dict] = None,
             stream: bool = False, on_token=None) -> Dict:
        """Unified chat. Returns dict with 'content' and optional 'tool_calls'."""
        if self.provider == "anthropic":
            return self._chat_anthropic(messages, tools)
        return self._chat_openai(messages, tools, stream, on_token)

    def _chat_openai(self, messages, tools, stream, on_token) -> Dict:
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": 4096,
            "temperature": 0.7,
            "stream": stream and on_token is not None,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        try:
            resp = requests.post(
                f"{self.base_url}/chat/completions",
                headers=self._headers(),
                json=payload,
                timeout=120,
                stream=payload["stream"],
            )
            resp.raise_for_status()

            if payload["stream"]:
                return self._handle_stream(resp, on_token)

            data = resp.json()
            msg = data["choices"][0]["message"]
            return {
                "content": msg.get("content", ""),
                "tool_calls": msg.get("tool_calls", []),
            }
        except requests.exceptions.HTTPError as e:
            return {"content": f"HTTP Error {e.response.status_code}: {e.response.text[:300]}", "tool_calls": []}
        except Exception as e:
            return {"content": f"Error: {str(e)}", "tool_calls": []}

    def _handle_stream(self, resp, on_token) -> Dict:
        """Parse SSE stream, collecting both text tokens and tool call deltas."""
        full_content = ""
        # tool_calls_map: index -> {id, name, arguments_so_far}
        tool_calls_map: Dict[int, Dict] = {}

        try:
            for line in resp.iter_lines():
                if not line:
                    continue
                line = line.decode("utf-8") if isinstance(line, bytes) else line
                if line.startswith("data: "):
                    line = line[6:]
                if line == "[DONE]":
                    break
                try:
                    data = json.loads(line)
                    delta = data["choices"][0].get("delta", {})

                    # Content token
                    token = delta.get("content") or ""
                    if token:
                        full_content += token
                        if on_token:
                            on_token(token)

                    # Tool call delta (accumulate arguments per index)
                    for tc_delta in delta.get("tool_calls", []):
                        idx = tc_delta.get("index", 0)
                        if idx not in tool_calls_map:
                            tool_calls_map[idx] = {
                                "id": tc_delta.get("id", f"call_{idx}"),
                                "function": {
                                    "name": tc_delta.get("function", {}).get("name", ""),
                                    "arguments": "",
                                }
                            }
                        else:
                            # Merge name if provided in later chunks
                            fn = tc_delta.get("function", {})
                            if fn.get("name"):
                                tool_calls_map[idx]["function"]["name"] = fn["name"]
                            tool_calls_map[idx]["function"]["arguments"] += fn.get("arguments", "")
                        # Update id if we get it later
                        if tc_delta.get("id"):
                            tool_calls_map[idx]["id"] = tc_delta["id"]

                except (json.JSONDecodeError, KeyError, IndexError):
                    pass
        except Exception:
            pass

        tool_calls = [tool_calls_map[k] for k in sorted(tool_calls_map.keys())]
        return {"content": full_content, "tool_calls": tool_calls}

    def _chat_anthropic(self, messages, tools) -> Dict:
        system = ""
        filtered = []
        for m in messages:
            if m["role"] == "system":
                system = m["content"]
            else:
                filtered.append(m)

        payload: Dict[str, Any] = {
            "model": self.model,
            "max_tokens": 4096,
            "messages": filtered,
        }
        if system:
            payload["system"] = system
        if tools:
            payload["tools"] = [
                {
                    "name": t["function"]["name"],
                    "description": t["function"]["description"],
                    "input_schema": t["function"]["parameters"],
                }
                for t in tools
            ]

        try:
            resp = requests.post(
                f"{self.base_url}/messages",
                headers=self._headers(),
                json=payload,
                timeout=120,
            )
            resp.raise_for_status()
            data = resp.json()

            content_blocks = data.get("content", [])
            text = " ".join(b.get("text", "") for b in content_blocks if b.get("type") == "text")
            tool_calls = []
            for b in content_blocks:
                if b.get("type") == "tool_use":
                    tool_calls.append({
                        "id": b.get("id", ""),
                        "function": {
                            "name": b.get("name", ""),
                            "arguments": json.dumps(b.get("input", {})),
                        }
                    })
            return {"content": text, "tool_calls": tool_calls}
        except Exception as e:
            return {"content": f"Anthropic error: {e}", "tool_calls": []}


# ═══════════════════════════════════════════════
# CORE TOOLS
# ═══════════════════════════════════════════════
BASE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read contents of a file",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path to read"},
                    "start_line": {"type": "integer", "description": "Start line (optional)"},
                    "end_line": {"type": "integer", "description": "End line (optional)"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write content to a file",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                    "append": {"type": "boolean", "description": "Append instead of overwrite"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "List directory contents with file sizes",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string", "description": "Directory path"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Execute a shell command",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "cwd": {"type": "string", "description": "Working directory"},
                    "timeout": {"type": "integer", "description": "Timeout in seconds (default 30)"},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": "Search for files or content recursively",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "path": {"type": "string", "description": "Root path to search"},
                    "content_search": {"type": "boolean", "description": "Search file contents"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "memory_recall",
            "description": "Search conversation memory and notes",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "What to recall"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "memory_save",
            "description": "Save a note or piece of information to memory",
            "parameters": {
                "type": "object",
                "properties": {
                    "content": {"type": "string"},
                    "tags": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Edit a specific section of a file",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "old_text": {"type": "string", "description": "Exact text to replace"},
                    "new_text": {"type": "string", "description": "Replacement text"},
                },
                "required": ["path", "old_text", "new_text"],
            },
        },
    },
]

ALL_TOOLS = BASE_TOOLS + BROWSER_TOOLS + SKILL_TOOLS + (VOICE_TOOLS if VOICE_AVAILABLE else [])


def execute_tool(name: str, args: Dict, workspace: str) -> Dict:
    """Dispatch tool calls to their handlers."""
    try:
        if name in [t["function"]["name"] for t in BROWSER_TOOLS]:
            return execute_browser_tool(name, args)
        if name in [t["function"]["name"] for t in SKILL_TOOLS]:
            return execute_skill_tool(name, args)
        if VOICE_AVAILABLE and name in [t["function"]["name"] for t in VOICE_TOOLS]:
            return execute_voice_tool(name, args)
        if EMAIL_AVAILABLE and name in [t["function"]["name"] for t in EMAIL_TOOLS]:
            return execute_email_tool(name, args)

        # Base tools
        if name == "read_file":
            path = Path(args["path"])
            if not path.is_absolute():
                path = Path(workspace) / path
            if not path.exists():
                return {"error": f"File not found: {path}"}
            content = path.read_text(encoding="utf-8", errors="replace")
            lines = content.splitlines()
            start = args.get("start_line", 1) - 1
            end = args.get("end_line", len(lines))
            sliced = "\n".join(lines[start:end])
            return {"content": sliced, "lines": len(lines), "path": str(path)}

        elif name == "write_file":
            path = Path(args["path"])
            if not path.is_absolute():
                path = Path(workspace) / path
            path.parent.mkdir(parents=True, exist_ok=True)
            mode = "a" if args.get("append") else "w"
            with open(path, mode, encoding="utf-8") as f:
                f.write(args["content"])
            return {"success": True, "path": str(path), "bytes": len(args["content"])}

        elif name == "edit_file":
            path = Path(args["path"])
            if not path.is_absolute():
                path = Path(workspace) / path
            content = path.read_text(encoding="utf-8")
            if args["old_text"] not in content:
                return {"error": "Text not found in file"}
            new_content = content.replace(args["old_text"], args["new_text"], 1)
            path.write_text(new_content, encoding="utf-8")
            return {"success": True, "path": str(path)}

        elif name == "list_dir":
            p = Path(args.get("path", workspace))
            if not p.is_absolute():
                p = Path(workspace) / p
            if not p.exists():
                return {"error": f"Path not found: {p}"}
            items = []
            for item in sorted(p.iterdir()):
                stat = item.stat()
                items.append({
                    "name": item.name,
                    "type": "dir" if item.is_dir() else "file",
                    "size": stat.st_size if item.is_file() else 0,
                    "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                })
            return {"items": items, "count": len(items), "path": str(p)}

        elif name == "run_command":
            cmd = args["command"]
            cwd = args.get("cwd", workspace)
            timeout = args.get("timeout", 30)
            try:
                result = subprocess.run(
                    cmd, shell=True, capture_output=True, text=True,
                    cwd=cwd, timeout=timeout
                )
                return {
                    "stdout": result.stdout[:8000],
                    "stderr": result.stderr[:2000],
                    "returncode": result.returncode,
                }
            except subprocess.TimeoutExpired:
                return {"error": f"Command timed out after {timeout}s"}

        elif name == "search_files":
            root = Path(args.get("path", workspace))
            query = args["query"].lower()
            results = []
            content_search = args.get("content_search", False)
            for p in root.rglob("*"):
                if p.is_file():
                    if query in p.name.lower():
                        results.append({"path": str(p), "match": "filename"})
                    elif content_search and p.suffix in {".py", ".js", ".ts", ".txt", ".md", ".json"}:
                        try:
                            text = p.read_text(encoding="utf-8", errors="ignore")
                            if query in text.lower():
                                # Find line number
                                for i, line in enumerate(text.splitlines(), 1):
                                    if query in line.lower():
                                        results.append({"path": str(p), "line": i, "match": line.strip()[:100]})
                                        break
                        except Exception:
                            pass
                if len(results) >= 50:
                    break
            return {"results": results[:50], "count": len(results)}

        elif name == "memory_recall":
            mem = get_memory_engine(DB_PATH)
            results = mem.recall(args["query"], top_k=5)
            return {"results": results}

        elif name == "memory_save":
            mem = get_memory_engine(DB_PATH)
            nid = mem.memorize(
                args["content"],
                tags=args.get("tags", []),
                source="user_note",
                importance=0.9,
            )
            return {"success": True, "id": nid}

        else:
            return {"error": f"Unknown tool: {name}"}

    except Exception as e:
        import traceback
        return {"error": str(e), "traceback": traceback.format_exc()[-500:]}


# ═══════════════════════════════════════════════
# AI WORKER THREAD
# ═══════════════════════════════════════════════
class AIWorker(QThread):
    token_signal   = Signal(str)          # Streaming token
    done_signal    = Signal(str, list)    # Final content, tool_results
    error_signal   = Signal(str)
    tool_signal    = Signal(str, dict)    # Tool name, args

    def __init__(self, client: AIClient, messages: List[Dict],
                 tools: List[Dict], workspace: str, stream: bool = True):
        super().__init__()
        self.client    = client
        self.messages  = messages
        self.tools     = tools
        self.workspace = workspace
        self.stream    = stream
        self._stop     = False

    def run(self):
        try:
            response = self.client.chat(
                self.messages,
                tools=self.tools,
                stream=self.stream,
                on_token=self.token_signal.emit,
            )
            content    = response.get("content", "")
            tool_calls = response.get("tool_calls", [])

            tool_results = []
            for tc in tool_calls:
                fn   = tc.get("function", {})
                name = fn.get("name", "")
                try:
                    args_raw = fn.get("arguments", "{}")
                    args = json.loads(args_raw) if isinstance(args_raw, str) else args_raw
                except Exception:
                    args = {}

                self.tool_signal.emit(name, args)
                result = execute_tool(name, args, self.workspace)
                tool_results.append({
                    "tool_call_id": tc.get("id", ""),
                    "role": "tool",
                    "content": json.dumps(result),
                    "name": name,
                })

            self.done_signal.emit(content, tool_results)
        except Exception as e:
            self.error_signal.emit(str(e))


# ═══════════════════════════════════════════════
# SYNTAX HIGHLIGHTER
# ═══════════════════════════════════════════════
class SyntaxHighlighter(QSyntaxHighlighter):
    RULES: Dict[str, Dict] = {
        "python": {
            "keywords": r'\b(False|None|True|and|as|assert|async|await|break|class|continue|def|del|elif|else|except|finally|for|from|global|if|import|in|is|lambda|nonlocal|not|or|pass|raise|return|try|while|with|yield)\b',
            "string":   r'("""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"[^"\n]*"|\'[^\'\n]*\')',
            "comment":  r'#[^\n]*',
            "number":   r'\b\d+\.?\d*\b',
            "func":     r'\bdef\s+(\w+)',
            "class_def":r'\bclass\s+(\w+)',
            "decorator":r'@\w+',
            "builtin":  r'\b(print|len|range|int|str|float|bool|list|dict|tuple|set|type|isinstance|hasattr|getattr|setattr|open|super|self|cls)\b',
        },
        "javascript": {
            "keywords": r'\b(var|let|const|function|return|if|else|for|while|do|switch|case|break|continue|new|this|typeof|instanceof|class|extends|super|import|export|from|default|async|await|try|catch|finally|throw|null|undefined|true|false)\b',
            "string":   r'(`[^`]*`|"[^"\n]*"|\'[^\'\n]*\')',
            "comment":  r'(//[^\n]*|/\*[\s\S]*?\*/)',
            "number":   r'\b\d+\.?\d*\b',
        },
    }

    COLORS = {
        "keywords": "#569cd6",
        "string":   "#ce9178",
        "comment":  "#6a9955",
        "number":   "#b5cea8",
        "func":     "#dcdcaa",
        "class_def":"#4ec9b0",
        "decorator":"#c586c0",
        "builtin":  "#4ec9b0",
    }

    def __init__(self, parent, language: str = "python"):
        super().__init__(parent)
        self.language = language
        self._compile_rules()

    def _compile_rules(self):
        import re
        self._rules = []
        lang_rules = self.RULES.get(self.language, self.RULES.get("python", {}))
        for key, pattern in lang_rules.items():
            fmt = QTextCharFormat()
            color = self.COLORS.get(key, "#d4d4d4")
            fmt.setForeground(QColor(color))
            if key in ("keywords", "class_def"):
                fmt.setFontWeight(QFont.Bold)
            self._rules.append((re.compile(pattern), fmt))

    def highlightBlock(self, text: str):
        for pattern, fmt in self._rules:
            for m in pattern.finditer(text):
                start, end = m.start(), m.end()
                # Use first group if available (for def/class captures)
                if m.lastindex and m.lastindex >= 1:
                    try:
                        start, end = m.start(1), m.end(1)
                    except Exception:
                        pass
                self.setFormat(start, end - start, fmt)


# ═══════════════════════════════════════════════
# CODE EDITOR
# ═══════════════════════════════════════════════
class CodeEditor(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        self.current_file: Optional[str] = None
        self.highlighter: Optional[SyntaxHighlighter] = None
        self._setup()

    def _setup(self):
        font = QFont("Consolas", 13)
        font.setFixedPitch(True)
        self.setFont(font)
        self.setTabStopDistance(32)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setStyleSheet("""
            QPlainTextEdit {
                background: #1e1e1e;
                color: #d4d4d4;
                border: none;
                padding: 8px;
                selection-background-color: #264f78;
            }
        """)
        self._apply_highlighter("python")

    def _apply_highlighter(self, language: str):
        if self.highlighter:
            self.highlighter.setDocument(None)
        self.highlighter = SyntaxHighlighter(self.document(), language)

    def load_file(self, path: str):
        try:
            content = Path(path).read_text(encoding="utf-8", errors="replace")
            self.setPlainText(content)
            self.current_file = path
            ext = Path(path).suffix.lower()
            lang = {".py": "python", ".js": "javascript", ".ts": "javascript"}.get(ext, "python")
            self._apply_highlighter(lang)
        except Exception as e:
            self.setPlainText(f"Error loading file: {e}")

    def save_file(self) -> bool:
        if not self.current_file:
            return False
        try:
            Path(self.current_file).write_text(self.toPlainText(), encoding="utf-8")
            return True
        except Exception:
            return False

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Tab:
            # 4-space indent
            cursor = self.textCursor()
            cursor.insertText("    ")
        elif event.key() == Qt.Key_Return:
            # Auto-indent
            cursor = self.textCursor()
            block = cursor.block().text()
            indent = len(block) - len(block.lstrip())
            indent_str = " " * indent
            if block.rstrip().endswith(":"):
                indent_str += "    "
            cursor.insertText("\n" + indent_str)
        else:
            super().keyPressEvent(event)


# ═══════════════════════════════════════════════
# TERMINAL PANEL
# ═══════════════════════════════════════════════
class TerminalWidget(QWidget):
    def __init__(self, workspace: str):
        super().__init__()
        self.workspace = workspace
        self.process = QProcess()
        self._setup_ui()
        self._setup_process()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Output area
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setFont(QFont("Consolas", 12))
        self.output.setStyleSheet("""
            QPlainTextEdit {
                background: #0c0c0c;
                color: #cccccc;
                border: none;
                padding: 8px;
            }
        """)
        layout.addWidget(self.output)

        # Input row
        input_row = QWidget()
        input_layout = QHBoxLayout(input_row)
        input_layout.setContentsMargins(4, 4, 4, 4)

        self.prompt_label = QLabel("$ ")
        self.prompt_label.setFont(QFont("Consolas", 12))
        self.prompt_label.setStyleSheet("color: #4fc1ff;")

        self.input = QLineEdit()
        self.input.setFont(QFont("Consolas", 12))
        self.input.setStyleSheet("""
            QLineEdit {
                background: #0c0c0c;
                color: #cccccc;
                border: none;
                padding: 4px;
            }
        """)
        self.input.returnPressed.connect(self._run_command)

        input_layout.addWidget(self.prompt_label)
        input_layout.addWidget(self.input)
        layout.addWidget(input_row)

        self._cmd_history: List[str] = []
        self._hist_idx = 0

    def _setup_process(self):
        self.process.setWorkingDirectory(self.workspace)
        self.process.readyReadStandardOutput.connect(self._on_stdout)
        self.process.readyReadStandardError.connect(self._on_stderr)
        self.process.finished.connect(lambda code, _: self._append(f"\n[Exit: {code}]\n", "#888"))

    def _run_command(self):
        cmd = self.input.text().strip()
        if not cmd:
            return
        self._cmd_history.append(cmd)
        self._hist_idx = len(self._cmd_history)
        self.input.clear()
        self._append(f"$ {cmd}\n", "#4fc1ff")

        self.process.start("bash", ["-c", cmd])

    def _on_stdout(self):
        data = self.process.readAllStandardOutput().data().decode("utf-8", errors="replace")
        self._append(data, "#cccccc")

    def _on_stderr(self):
        data = self.process.readAllStandardError().data().decode("utf-8", errors="replace")
        self._append(data, "#f44747")

    def _append(self, text: str, color: str = "#cccccc"):
        cursor = self.output.textCursor()
        cursor.movePosition(QTextCursor.End)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        cursor.insertText(text, fmt)
        self.output.setTextCursor(cursor)
        self.output.ensureCursorVisible()

    def set_workspace(self, path: str):
        self.workspace = path
        self.process.setWorkingDirectory(path)


# ═══════════════════════════════════════════════
# FILE BROWSER
# ═══════════════════════════════════════════════
class FileBrowser(QTreeWidget):
    file_opened = Signal(str)

    def __init__(self):
        super().__init__()
        self.setHeaderHidden(True)
        self.setStyleSheet("""
            QTreeWidget {
                background: #252526;
                color: #cccccc;
                border: none;
                font-size: 13px;
            }
            QTreeWidget::item:hover { background: #2a2d2e; }
            QTreeWidget::item:selected { background: #094771; }
        """)
        self.itemDoubleClicked.connect(self._on_double_click)
        self.setAnimated(True)

    def load(self, path: str):
        self.clear()
        root = QTreeWidgetItem(self, [Path(path).name])
        root.setData(0, Qt.UserRole, path)
        self._populate(root, Path(path))
        root.setExpanded(True)

    def _populate(self, parent: QTreeWidgetItem, path: Path, depth: int = 0):
        if depth > 4:
            return
        try:
            entries = sorted(path.iterdir(), key=lambda e: (e.is_file(), e.name.lower()))
            for entry in entries:
                if entry.name.startswith(".") and entry.name not in {".env", ".gitignore"}:
                    continue
                item = QTreeWidgetItem(parent, [entry.name])
                item.setData(0, Qt.UserRole, str(entry))
                if entry.is_dir():
                    item.setForeground(0, QColor("#c5c5c5"))
                    self._populate(item, entry, depth + 1)
                else:
                    # Color by extension
                    ext = entry.suffix.lower()
                    color = {
                        ".py": "#dcdcaa", ".js": "#dcdcaa", ".ts": "#dcdcaa",
                        ".json": "#4ec9b0", ".md": "#9cdcfe", ".txt": "#cccccc",
                        ".html": "#f44747", ".css": "#ce9178",
                    }.get(ext, "#858585")
                    item.setForeground(0, QColor(color))
        except PermissionError:
            pass

    def _on_double_click(self, item: QTreeWidgetItem, _col: int):
        path = item.data(0, Qt.UserRole)
        if path and Path(path).is_file():
            self.file_opened.emit(path)


# ═══════════════════════════════════════════════
# CHAT WIDGET
# ═══════════════════════════════════════════════
class ChatWidget(QWidget):
    message_submitted = Signal(str)

    def __init__(self):
        super().__init__()
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Messages area
        self.messages_area = QTextBrowser()
        self.messages_area.setOpenExternalLinks(True)
        self.messages_area.setStyleSheet("""
            QTextBrowser {
                background: #1e1e1e;
                color: #d4d4d4;
                border: none;
                padding: 16px;
                font-size: 14px;
                line-height: 1.6;
            }
        """)
        self.messages_area.setFont(QFont("Segoe UI", 13))
        layout.addWidget(self.messages_area)

        # Thinking indicator
        self.thinking_label = QLabel("⏳ Thinking…")
        self.thinking_label.setStyleSheet("color: #858585; padding: 4px 16px; font-style: italic;")
        self.thinking_label.hide()
        layout.addWidget(self.thinking_label)

        # Input area
        input_container = QWidget()
        input_container.setStyleSheet("background: #252526; border-top: 1px solid #333;")
        input_layout = QHBoxLayout(input_container)
        input_layout.setContentsMargins(12, 8, 12, 8)
        input_layout.setSpacing(8)

        self.input_box = QTextEdit()
        self.input_box.setMaximumHeight(120)
        self.input_box.setMinimumHeight(40)
        self.input_box.setPlaceholderText("Message Sentience…  (Ctrl+Enter to send)")
        self.input_box.setStyleSheet("""
            QTextEdit {
                background: #3c3c3c;
                color: #d4d4d4;
                border: 1px solid #555;
                border-radius: 8px;
                padding: 8px;
                font-size: 14px;
            }
            QTextEdit:focus { border-color: #007acc; }
        """)

        send_btn = QPushButton("⬆")
        send_btn.setFixedSize(36, 36)
        send_btn.setStyleSheet("""
            QPushButton {
                background: #007acc;
                color: white;
                border: none;
                border-radius: 18px;
                font-size: 16px;
            }
            QPushButton:hover { background: #0098ff; }
        """)
        send_btn.clicked.connect(self._send)

        input_layout.addWidget(self.input_box)
        input_layout.addWidget(send_btn)
        layout.addWidget(input_container)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Return and event.modifiers() == Qt.ControlModifier:
            self._send()
        super().keyPressEvent(event)

    def _send(self):
        text = self.input_box.toPlainText().strip()
        if text:
            self.input_box.clear()
            self.message_submitted.emit(text)

    def add_user_message(self, text: str):
        self._append_html(
            f'<div style="margin:12px 0;padding:10px 14px;background:#264f78;'
            f'border-radius:8px;border-left:3px solid #007acc;">'
            f'<span style="color:#9cdcfe;font-weight:bold;">You</span><br>'
            f'<span style="color:#d4d4d4">{self._escape(text)}</span></div>'
        )

    def begin_assistant_message(self):
        """Start a streaming assistant message — header via HTML, body via plain cursor."""
        self._append_html(
            '<div style="margin:12px 0;padding:10px 14px;background:#252526;'
            'border-radius:8px;border-left:3px solid #2d7d46;">'
            '<span style="color:#4ec9b0;font-weight:bold;">Sentience</span><br>'
        )

    def append_token(self, token: str):
        """Append a streaming token using plain text format (avoids broken HTML)."""
        cursor = self.messages_area.textCursor()
        cursor.movePosition(QTextCursor.End)
        fmt = QTextCharFormat()
        fmt.setForeground(QColor("#d4d4d4"))
        cursor.insertText(token, fmt)
        self.messages_area.setTextCursor(cursor)
        self.messages_area.ensureCursorVisible()

    def end_assistant_message(self):
        """Close the streaming block with a separator line."""
        cursor = self.messages_area.textCursor()
        cursor.movePosition(QTextCursor.End)
        cursor.insertText("\n", QTextCharFormat())
        self.messages_area.setTextCursor(cursor)

    def add_tool_call(self, name: str, args: Dict):
        preview = json.dumps(args)[:120]
        self._append_html(
            f'<div style="margin:4px 0 4px 20px;padding:6px 10px;background:#1a2a1a;'
            f'border-radius:4px;border-left:2px solid #4ec9b0;">'
            f'<span style="color:#6a9955;font-family:Consolas;font-size:12px">'
            f'🔧 {name}({preview})</span></div>'
        )

    def add_assistant_message(self, text: str):
        """Add a complete (non-streaming) assistant message."""
        html = self._format_message(text)
        self._append_html(
            f'<div style="margin:12px 0;padding:10px 14px;background:#252526;'
            f'border-radius:8px;border-left:3px solid #2d7d46;">'
            f'<span style="color:#4ec9b0;font-weight:bold;">Sentience</span><br>'
            f'<span style="color:#d4d4d4">{html}</span></div>'
        )

    def set_thinking(self, thinking: bool):
        self.thinking_label.setVisible(thinking)

    def _format_message(self, text: str) -> str:
        # Code blocks
        text = re.sub(
            r'```(\w*)\n?([\s\S]*?)```',
            lambda m: f'<pre style="background:#0d1117;padding:10px;border-radius:4px;'
                      f'font-family:Consolas;font-size:12px;color:#e6edf3;overflow-x:auto">'
                      f'{self._escape(m.group(2))}</pre>',
            text
        )
        # Inline code
        text = re.sub(
            r'`([^`]+)`',
            r'<code style="background:#0d1117;padding:2px 4px;border-radius:3px;'
            r'font-family:Consolas;font-size:12px;color:#e6edf3">\1</code>',
            text
        )
        # Bold
        text = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', text)
        # Newlines
        text = text.replace("\n", "<br>")
        return text

    def _escape(self, text: str) -> str:
        return (text.replace("&", "&amp;")
                    .replace("<", "&lt;")
                    .replace(">", "&gt;"))

    def _append_html(self, html: str):
        self.messages_area.moveCursor(QTextCursor.End)
        self.messages_area.insertHtml(html)
        self.messages_area.moveCursor(QTextCursor.End)

    def clear_chat(self):
        self.messages_area.clear()


# ═══════════════════════════════════════════════
# SETTINGS DIALOG
# ═══════════════════════════════════════════════
class SettingsDialog(QDialog):
    settings_saved = Signal(dict)

    def __init__(self, settings: Dict, parent=None):
        super().__init__(parent)
        self.settings = dict(settings)
        self.setWindowTitle("Sentience Settings")
        self.setMinimumWidth(520)
        self.setStyleSheet("""
            QDialog { background: #252526; color: #d4d4d4; }
            QLabel { color: #d4d4d4; }
            QLineEdit, QComboBox, QSpinBox {
                background: #3c3c3c; color: #d4d4d4; border: 1px solid #555;
                padding: 6px; border-radius: 4px;
            }
            QGroupBox { color: #9cdcfe; font-weight: bold; border: 1px solid #333; padding: 8px; margin-top: 8px; }
            QPushButton { background: #007acc; color: white; border: none; padding: 8px 16px; border-radius: 4px; }
            QPushButton:hover { background: #0098ff; }
            QCheckBox { color: #d4d4d4; }
        """)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        tabs = QTabWidget()
        tabs.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #333; background: #252526; }
            QTabBar::tab { background: #2d2d2d; color: #ccc; padding: 8px 16px; }
            QTabBar::tab:selected { background: #252526; color: #fff; }
        """)

        # ── AI Tab ──
        ai_tab = QWidget()
        ai_form = QFormLayout(ai_tab)
        ai_form.setSpacing(12)

        self.provider_cb = QComboBox()
        for key, cfg in PROVIDERS.items():
            self.provider_cb.addItem(cfg["name"], key)
        idx = list(PROVIDERS.keys()).index(self.settings.get("provider", "groq"))
        self.provider_cb.setCurrentIndex(idx)
        self.provider_cb.currentIndexChanged.connect(self._update_models)

        self.model_cb = QComboBox()
        self._update_models()

        self.api_key_edit = QLineEdit(self.settings.get("api_key", ""))
        self.api_key_edit.setEchoMode(QLineEdit.Password)
        self.api_key_edit.setPlaceholderText("sk-… (leave blank for Ollama)")

        self.temp_spin = QSpinBox()
        self.temp_spin.setRange(0, 100)
        self.temp_spin.setValue(int(self.settings.get("temperature", 0.7) * 100))
        self.temp_spin.setSuffix("%")

        self.ctx_spin = QSpinBox()
        self.ctx_spin.setRange(1000, 128000)
        self.ctx_spin.setSingleStep(1000)
        self.ctx_spin.setValue(self.settings.get("context_tokens", 8000))

        self.stream_cb = QCheckBox("Streaming responses")
        self.stream_cb.setChecked(self.settings.get("stream", True))

        ai_form.addRow("Provider:", self.provider_cb)
        ai_form.addRow("Model:", self.model_cb)
        ai_form.addRow("API Key:", self.api_key_edit)
        ai_form.addRow("Temperature:", self.temp_spin)
        ai_form.addRow("Context tokens:", self.ctx_spin)
        ai_form.addRow(self.stream_cb)
        tabs.addTab(ai_tab, "AI")

        # ── Workspace Tab ──
        ws_tab = QWidget()
        ws_form = QFormLayout(ws_tab)
        ws_form.setSpacing(12)

        ws_row = QWidget()
        ws_layout = QHBoxLayout(ws_row)
        ws_layout.setContentsMargins(0, 0, 0, 0)
        self.workspace_edit = QLineEdit(self.settings.get("workspace", str(Path.home())))
        browse_btn = QPushButton("Browse")
        browse_btn.clicked.connect(self._browse_ws)
        ws_layout.addWidget(self.workspace_edit)
        ws_layout.addWidget(browse_btn)

        self.font_spin = QSpinBox()
        self.font_spin.setRange(8, 24)
        self.font_spin.setValue(self.settings.get("font_size", 13))

        self.memory_cb = QCheckBox("Auto-memorize important responses")
        self.memory_cb.setChecked(self.settings.get("auto_memory", True))

        ws_form.addRow("Workspace:", ws_row)
        ws_form.addRow("Font size:", self.font_spin)
        ws_form.addRow(self.memory_cb)
        tabs.addTab(ws_tab, "Workspace")

        layout.addWidget(tabs)

        # Buttons
        btns = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        btns.accepted.connect(self._save)
        btns.rejected.connect(self.reject)
        btns.setStyleSheet("QPushButton { min-width: 80px; }")
        layout.addWidget(btns)

    def _update_models(self):
        provider_key = self.provider_cb.currentData()
        self.model_cb.clear()
        models = PROVIDERS.get(provider_key, {}).get("models", [])
        self.model_cb.addItems(models)
        current_model = self.settings.get("model", "")
        if current_model in models:
            self.model_cb.setCurrentText(current_model)

    def _browse_ws(self):
        path = QFileDialog.getExistingDirectory(self, "Select Workspace")
        if path:
            self.workspace_edit.setText(path)

    def _save(self):
        self.settings.update({
            "provider":       self.provider_cb.currentData(),
            "model":          self.model_cb.currentText(),
            "api_key":        self.api_key_edit.text(),
            "temperature":    self.temp_spin.value() / 100.0,
            "context_tokens": self.ctx_spin.value(),
            "stream":         self.stream_cb.isChecked(),
            "workspace":      self.workspace_edit.text(),
            "font_size":      self.font_spin.value(),
            "auto_memory":    self.memory_cb.isChecked(),
        })
        self.settings_saved.emit(self.settings)
        self.accept()


# ═══════════════════════════════════════════════
# MAIN WINDOW
# ═══════════════════════════════════════════════
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = self._load_settings()
        self.ai_client: Optional[AIClient] = None
        self.worker: Optional[AIWorker] = None
        self.session_id: str = ""
        self._streaming = False
        self._stream_buffer = ""

        self.setWindowTitle(f"Sentience v{APP_VERSION}")
        self.setMinimumSize(1200, 750)
        self.resize(1440, 900)

        self._apply_theme()
        self._setup_menu()
        self._setup_toolbar()
        self._setup_central()
        self._setup_statusbar()

        self._init_session()
        self._init_ai()

        # Startup greeting
        QTimer.singleShot(200, self._startup_greeting)

    # ── Settings ─────────────────────────────
    def _load_settings(self) -> Dict:
        try:
            if SETTINGS_PATH.exists():
                loaded = json.loads(SETTINGS_PATH.read_text())
                return {**DEFAULT_SETTINGS, **loaded}
        except Exception:
            pass
        return dict(DEFAULT_SETTINGS)

    def _save_settings(self, settings: Dict):
        self.settings = settings
        SETTINGS_PATH.write_text(json.dumps(settings, indent=2))
        self._init_ai()
        self.file_browser.load(settings.get("workspace", str(Path.home())))
        self.terminal.set_workspace(settings.get("workspace", str(Path.home())))
        self._update_status_bar()

    # ── Session ───────────────────────────────
    def _init_session(self):
        mem = get_memory_engine(DB_PATH)
        sid = self.settings.get("session_id", "")
        if sid:
            # Check it still exists
            sessions = mem.list_sessions()
            if not any(s["id"] == sid for s in sessions):
                sid = ""
        if not sid:
            sid = mem.create_session("New Chat")
            self.settings["session_id"] = sid
        self.session_id = sid

    def _new_session(self):
        mem = get_memory_engine(DB_PATH)
        self.session_id = mem.create_session("New Chat")
        self.settings["session_id"] = self.session_id
        self.chat_widget.clear_chat()
        self.statusBar().showMessage("New conversation started", 3000)

    # ── AI ────────────────────────────────────
    def _init_ai(self):
        self.ai_client = AIClient(
            provider=self.settings.get("provider", "groq"),
            model=self.settings.get("model", "llama-3.3-70b-versatile"),
            api_key=self.settings.get("api_key", ""),
        )
        self._update_status_bar()

    # ── UI Setup ──────────────────────────────
    def _apply_theme(self):
        self.setStyleSheet("""
            QMainWindow, QWidget { background: #1e1e1e; color: #d4d4d4; }
            QMenuBar { background: #2d2d2d; color: #d4d4d4; border-bottom: 1px solid #333; }
            QMenuBar::item:selected { background: #094771; }
            QMenu { background: #252526; color: #d4d4d4; border: 1px solid #333; }
            QMenu::item:selected { background: #094771; }
            QToolBar { background: #2d2d2d; border: none; padding: 2px; spacing: 4px; }
            QStatusBar { background: #007acc; color: #fff; font-size: 12px; }
            QStatusBar::item { border: none; }
            QSplitter::handle { background: #333; }
            QScrollBar:vertical { background: #1e1e1e; width: 8px; }
            QScrollBar::handle:vertical { background: #555; border-radius: 4px; min-height: 20px; }
            QTabWidget::pane { border: 1px solid #333; background: #1e1e1e; }
            QTabBar::tab { background: #2d2d2d; color: #858585; padding: 8px 16px; border: 1px solid #333; }
            QTabBar::tab:selected { background: #1e1e1e; color: #fff; border-bottom: none; }
            QTabBar::tab:hover { background: #2a2d2e; color: #d4d4d4; }
        """)

    def _setup_menu(self):
        mb = self.menuBar()

        # File
        file_menu = mb.addMenu("File")
        file_menu.addAction(QAction("New File", self, shortcut="Ctrl+N", triggered=self._new_file))
        file_menu.addAction(QAction("Open File…", self, shortcut="Ctrl+O", triggered=self._open_file))
        file_menu.addAction(QAction("Save", self, shortcut="Ctrl+S", triggered=self._save_file))
        file_menu.addAction(QAction("Save As…", self, shortcut="Ctrl+Shift+S", triggered=self._save_file_as))
        file_menu.addSeparator()
        file_menu.addAction(QAction("Open Workspace…", self, triggered=self._open_workspace))
        file_menu.addSeparator()
        file_menu.addAction(QAction("Exit", self, shortcut="Ctrl+Q", triggered=self.close))

        # Chat
        chat_menu = mb.addMenu("Chat")
        chat_menu.addAction(QAction("New Conversation", self, shortcut="Ctrl+Shift+N", triggered=self._new_session))
        chat_menu.addAction(QAction("Browse History…", self, triggered=self._show_history))
        chat_menu.addSeparator()
        chat_menu.addAction(QAction("Memory Graph…", self, triggered=self._show_memory))
        chat_menu.addAction(QAction("Compress Context", self, triggered=self._compress_context))

        # Tools
        tools_menu = mb.addMenu("Tools")
        tools_menu.addAction(QAction("Skills Manager…", self, triggered=self._show_skills))
        tools_menu.addAction(QAction("Browser Panel", self, triggered=self._toggle_browser))
        tools_menu.addAction(QAction("Settings…", self, shortcut="Ctrl+,", triggered=self._open_settings))

        # Help
        help_menu = mb.addMenu("Help")
        help_menu.addAction(QAction("About Sentience", self, triggered=self._show_about))

    def _setup_toolbar(self):
        tb = self.addToolBar("Main")
        tb.setMovable(False)
        tb.setIconSize(QSize(20, 20))

        def _btn(label: str, tip: str, slot) -> QAction:
            act = QAction(label, self)
            act.setToolTip(tip)
            act.triggered.connect(slot)
            return act

        tb.addAction(_btn("💬 New Chat", "New conversation (Ctrl+Shift+N)", self._new_session))
        tb.addSeparator()
        tb.addAction(_btn("📂 Open", "Open file", self._open_file))
        tb.addAction(_btn("💾 Save", "Save file", self._save_file))
        tb.addSeparator()
        tb.addAction(_btn("⚙️ Settings", "Settings", self._open_settings))
        tb.addAction(_btn("🧠 Memory", "Memory graph", self._show_memory))
        tb.addSeparator()
        tb.addAction(_btn("🔧 Skills", "Skills manager", self._show_skills))

    def _setup_central(self):
        container = QWidget()
        self.setCentralWidget(container)
        main_layout = QHBoxLayout(container)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ── Left: file browser ──
        self.file_browser = FileBrowser()
        self.file_browser.setFixedWidth(220)
        self.file_browser.file_opened.connect(self._open_file_path)
        self.file_browser.load(self.settings.get("workspace", str(Path.home())))

        # ── Center: code editor + terminal ──
        center_splitter = QSplitter(Qt.Vertical)

        # Editor tabs
        self.editor_tabs = QTabWidget()
        self.editor_tabs.setTabsClosable(True)
        self.editor_tabs.tabCloseRequested.connect(self._close_editor_tab)
        self.code_editor = CodeEditor()
        self.editor_tabs.addTab(self.code_editor, "Untitled")

        # Terminal
        self.terminal = TerminalWidget(self.settings.get("workspace", str(Path.home())))

        center_splitter.addWidget(self.editor_tabs)
        center_splitter.addWidget(self.terminal)
        center_splitter.setSizes([600, 200])

        # ── Right: chat ──
        self.chat_widget = ChatWidget()
        self.chat_widget.setMinimumWidth(350)
        self.chat_widget.message_submitted.connect(self._handle_message)

        # ── Outer splitter ──
        outer_splitter = QSplitter(Qt.Horizontal)
        outer_splitter.addWidget(self.file_browser)
        outer_splitter.addWidget(center_splitter)
        outer_splitter.addWidget(self.chat_widget)
        outer_splitter.setSizes([220, 860, 360])

        main_layout.addWidget(outer_splitter)

    def _setup_statusbar(self):
        self._update_status_bar()

    def _update_status_bar(self):
        sb = self.statusBar()
        prov = self.settings.get("provider", "groq")
        model = self.settings.get("model", "")
        self.provider_label = QLabel(f"  {PROVIDERS.get(prov, {}).get('name', prov)} / {model}  ")
        self.provider_label.setStyleSheet("color: white;")
        sb.clearMessage()
        # Remove old permanent widgets
        for child in sb.findChildren(QLabel):
            child.deleteLater()
        sb.addPermanentWidget(self.provider_label)
        sb.showMessage("Ready")

    # ── File operations ──────────────────────
    def _new_file(self):
        editor = CodeEditor()
        self.editor_tabs.addTab(editor, "Untitled")
        self.editor_tabs.setCurrentWidget(editor)

    def _open_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open File", self.settings.get("workspace", "")
        )
        if path:
            self._open_file_path(path)

    def _open_file_path(self, path: str):
        # Check if already open
        for i in range(self.editor_tabs.count()):
            w = self.editor_tabs.widget(i)
            if hasattr(w, "current_file") and w.current_file == path:
                self.editor_tabs.setCurrentIndex(i)
                return
        editor = CodeEditor()
        editor.load_file(path)
        name = Path(path).name
        idx = self.editor_tabs.addTab(editor, name)
        self.editor_tabs.setCurrentIndex(idx)

    def _save_file(self):
        editor = self.editor_tabs.currentWidget()
        if isinstance(editor, CodeEditor):
            if editor.current_file:
                if editor.save_file():
                    self.statusBar().showMessage(f"Saved: {editor.current_file}", 3000)
            else:
                self._save_file_as()

    def _save_file_as(self):
        editor = self.editor_tabs.currentWidget()
        if not isinstance(editor, CodeEditor):
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save File", self.settings.get("workspace", "")
        )
        if path:
            editor.current_file = path
            editor.save_file()
            self.editor_tabs.setTabText(
                self.editor_tabs.currentIndex(), Path(path).name
            )
            self.statusBar().showMessage(f"Saved: {path}", 3000)

    def _close_editor_tab(self, idx: int):
        if self.editor_tabs.count() > 1:
            self.editor_tabs.removeTab(idx)

    def _open_workspace(self):
        path = QFileDialog.getExistingDirectory(self, "Open Workspace")
        if path:
            self.settings["workspace"] = path
            self._save_settings(self.settings)

    # ── Chat handling ─────────────────────────
    def _handle_message(self, text: str):
        if not self.ai_client:
            self.chat_widget.add_assistant_message("⚠️ No AI provider configured. Go to Settings.")
            return
        if self.worker and self.worker.isRunning():
            return

        # Add user message to memory
        mem = get_memory_engine(DB_PATH)
        mem.add_message(self.session_id, "user", text)

        self.chat_widget.add_user_message(text)
        self.chat_widget.set_thinking(True)

        # Build context
        builder = get_context_builder(self.settings.get("context_tokens", 8000))
        history = mem.get_context_window(self.session_id, self.settings.get("context_tokens", 8000))
        memories = []
        if self.settings.get("auto_memory", True):
            memories = mem.recall(text, top_k=3)

        workspace = self.settings.get("workspace", str(Path.home()))
        system_prompt = SYSTEM_PROMPT.format(
            workspace=workspace,
            time=datetime.now().strftime("%Y-%m-%d %H:%M"),
        )

        enhanced_system, messages = builder.build(
            system_prompt, history[:-1], text, memories, workspace
        )

        full_messages = [{"role": "system", "content": enhanced_system}] + messages

        do_stream = self.settings.get("stream", True)
        if do_stream:
            self._streaming = True
            self._stream_buffer = ""
            self.chat_widget.begin_assistant_message()

        self.worker = AIWorker(
            self.ai_client, full_messages, ALL_TOOLS, workspace, stream=do_stream
        )
        if do_stream:
            self.worker.token_signal.connect(self._on_token)
        self.worker.tool_signal.connect(self._on_tool_call)
        self.worker.done_signal.connect(self._on_done)
        self.worker.error_signal.connect(self._on_error)
        self.worker.start()

    def _on_token(self, token: str):
        self._stream_buffer += token
        self.chat_widget.append_token(token)

    def _on_tool_call(self, name: str, args: Dict):
        self.chat_widget.add_tool_call(name, args)
        self.statusBar().showMessage(f"🔧 Executing: {name}…")

    def _on_done(self, content: str, tool_results: List[Dict]):
        self.chat_widget.set_thinking(False)

        if self._streaming:
            self.chat_widget.end_assistant_message()
            final_content = self._stream_buffer
            self._streaming = False
            self._stream_buffer = ""
        else:
            final_content = content
            if content:
                self.chat_widget.add_assistant_message(content)

        # If there were tool results, do a follow-up call
        if tool_results:
            self._handle_tool_followup(tool_results, final_content)
            return

        # Save to memory
        if final_content:
            mem = get_memory_engine(DB_PATH)
            mem.add_message(self.session_id, "assistant", final_content)

        self.statusBar().showMessage("Ready")

    def _handle_tool_followup(self, tool_results: List[Dict], prev_content: str):
        """Send tool results back for a final response.
        
        Builds a clean message chain: system + history + assistant + tool results.
        Does NOT re-fetch from memory to avoid context duplication.
        """
        mem = get_memory_engine(DB_PATH)
        # Get history up to (not including) the current exchange
        history = mem.get_context_window(
            self.session_id,
            max_tokens=self.settings.get("context_tokens", 8000)
        )
        # history already contains the user message; drop last 2 to avoid duplication
        # since worker already got the full context
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT.format(
                workspace=self.settings.get("workspace", ""),
                time=datetime.now().strftime("%Y-%m-%d %H:%M"),
            )}
        ] + history

        # Append the assistant message that triggered tools
        if prev_content:
            messages.append({"role": "assistant", "content": prev_content})

        # Append tool results with correct OpenAI format (no extra 'name' key at top level)
        for tr in tool_results:
            messages.append({
                "role": "tool",
                "tool_call_id": tr.get("tool_call_id", "call_0"),
                "content": tr.get("content", "{}"),
            })

        do_stream = self.settings.get("stream", True)
        if do_stream:
            self._streaming = True
            self._stream_buffer = ""
            self.chat_widget.begin_assistant_message()

        self.worker = AIWorker(
            self.ai_client, messages, ALL_TOOLS,
            self.settings.get("workspace", str(Path.home())), stream=do_stream
        )
        if do_stream:
            self.worker.token_signal.connect(self._on_token)
        self.worker.done_signal.connect(self._on_done)
        self.worker.error_signal.connect(self._on_error)
        self.worker.start()

    def _on_error(self, error: str):
        self.chat_widget.set_thinking(False)
        if self._streaming:
            self.chat_widget.end_assistant_message()
            self._streaming = False
        self.chat_widget.add_assistant_message(f"⚠️ Error: {error}")
        self.statusBar().showMessage("Error", 3000)

    # ── Dialogs ───────────────────────────────
    def _open_settings(self):
        dlg = SettingsDialog(self.settings, self)
        dlg.settings_saved.connect(self._save_settings)
        dlg.exec()

    def _show_history(self):
        mem = get_memory_engine(DB_PATH)
        sessions = mem.list_sessions()
        if not sessions:
            QMessageBox.information(self, "History", "No conversation history.")
            return
        items = [f"{s['title']} ({s['updated_at'][:10]})" for s in sessions]
        item, ok = QInputDialog.getItem(self, "Conversation History", "Select:", items, 0, False)
        if ok:
            idx = items.index(item)
            self.session_id = sessions[idx]["id"]
            self.settings["session_id"] = self.session_id
            # Reload messages
            self.chat_widget.clear_chat()
            msgs = mem.get_messages(self.session_id)
            for m in msgs[-20:]:
                if m["role"] == "user":
                    self.chat_widget.add_user_message(m["content"])
                elif m["role"] == "assistant":
                    self.chat_widget.add_assistant_message(m["content"])

    def _show_memory(self):
        mem = get_memory_engine(DB_PATH)
        stats = mem.get_memory_stats()
        nodes = mem.get_all_nodes()
        info = (
            f"Memory Engine Stats\n\n"
            f"Nodes: {stats['memory_nodes']}\n"
            f"Sessions: {stats['sessions']}\n"
            f"Messages: {stats['total_messages']}\n"
            f"Embeddings: {stats['embeddings_type']}\n\n"
            f"Recent nodes:\n" +
            "\n".join(f"  [{n['source']}] {n['summary'][:60]}" for n in nodes[-10:])
        )
        QMessageBox.information(self, "Memory Graph", info)

    def _compress_context(self):
        mem = get_memory_engine(DB_PATH)
        compressed = mem.compress_session(self.session_id)
        self.statusBar().showMessage(f"Compressed {compressed} old messages", 3000)

    def _show_skills(self):
        reg = get_skill_registry()
        skills = reg.list_skills()
        info = "Available Skills:\n\n" + "\n".join(
            f"  {s['icon']} {s['name']} — {s['description']} (used {s['exec_count']}x)"
            for s in skills
        )
        QMessageBox.information(self, "Skills Manager", info)

    def _toggle_browser(self):
        from browser.automation import get_browser, PLAYWRIGHT_AVAILABLE
        if not PLAYWRIGHT_AVAILABLE:
            QMessageBox.warning(self, "Browser",
                "Playwright not installed.\n\nRun:\n  pip install playwright\n  playwright install chromium")
            return
        b = get_browser(headless=self.settings.get("browser_headless", True))
        if not b._started:
            result = b.start_sync()
            if result["success"]:
                self.statusBar().showMessage("Browser started", 3000)
            else:
                QMessageBox.warning(self, "Browser", f"Failed: {result['error']}")
        else:
            self.statusBar().showMessage("Browser already running", 2000)

    def _show_about(self):
        QMessageBox.about(self, f"Sentience v{APP_VERSION}",
            f"<h2>Sentience v{APP_VERSION}</h2>"
            "<p>Local AI Computer — Cursor + Zo + Claude Code combined.</p>"
            "<ul>"
            "<li>Multi-provider AI (Groq, OpenAI, Anthropic, Ollama)</li>"
            "<li>Streaming responses with tool use</li>"
            "<li>Memory engine with RAG + Obsidian-style notes</li>"
            "<li>Smart context compression</li>"
            "<li>Browser automation (Playwright)</li>"
            "<li>Pluggable skills system</li>"
            "<li>Syntax-highlighted editor + integrated terminal</li>"
            "<li>100% local with Ollama</li>"
            "</ul>"
            "<p><small>Built with PySide6 + Python</small></p>"
        )

    # ── Startup ───────────────────────────────
    def _startup_greeting(self):
        prov = PROVIDERS.get(self.settings.get("provider", "groq"), {}).get("name", "AI")
        has_key = bool(self.settings.get("api_key", ""))
        if not has_key and self.settings.get("provider", "groq") != "ollama":
            self.chat_widget.add_assistant_message(
                "👋 Welcome to Sentience!\n\n"
                "⚠️ No API key set. Go to **Settings** (Ctrl+,) to add your key.\n\n"
                "Free option: Use **Groq** — create a free key at console.groq.com"
            )
        else:
            self.chat_widget.add_assistant_message(
                f"👋 Welcome to Sentience! Connected to **{prov}**.\n\n"
                "I can help you:\n"
                "• Read, write, and edit files\n"
                "• Run shell commands\n"
                "• Search the web\n"
                "• Remember notes and context\n"
                "• Automate the browser\n\n"
                "What would you like to do?"
            )


# ═══════════════════════════════════════════════
# ENTRY POINT
# ═══════════════════════════════════════════════
def main():
    # High-DPI support
    if hasattr(Qt, "AA_EnableHighDpiScaling"):
        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    if hasattr(Qt, "AA_UseHighDpiPixmaps"):
        QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName("Sentience")
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")

    # Dark palette for native widgets
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor("#1e1e1e"))
    palette.setColor(QPalette.WindowText, QColor("#d4d4d4"))
    palette.setColor(QPalette.Base, QColor("#252526"))
    palette.setColor(QPalette.AlternateBase, QColor("#2d2d2d"))
    palette.setColor(QPalette.ToolTipBase, QColor("#252526"))
    palette.setColor(QPalette.ToolTipText, QColor("#d4d4d4"))
    palette.setColor(QPalette.Text, QColor("#d4d4d4"))
    palette.setColor(QPalette.Button, QColor("#2d2d2d"))
    palette.setColor(QPalette.ButtonText, QColor("#d4d4d4"))
    palette.setColor(QPalette.Highlight, QColor("#094771"))
    palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    app.setPalette(palette)

    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
