# Sentience v2.0

**Local AI Computer** — VS Code + Zo + Claude Code combined, running entirely on your machine.

## What It Is

Sentience is a desktop AI assistant with a full IDE-style interface. Think of it as:
- **Claude Code** — AI that can read/write files and run commands
- **Cursor** — code editor with inline AI
- **Zo** — skills system, browser automation, memory
- **Jarvis** — always-on, remembers everything

## Architecture

```
src/
├── main.py              # GUI (PySide6), AI client, tool dispatcher
├── memory/
│   └── engine.py        # SQLite vector store, RAG, Obsidian-style note graph
├── compression/
│   └── engine.py        # Smart context window management (fits any model)
├── browser/
│   └── automation.py    # Playwright: navigate, click, screenshot, search
├── skills/
│   └── registry.py      # Pluggable skills: calculator, git, notes, web, timer
├── voice/
│   └── controller.py    # Speech recognition + TTS
├── email_agent/
│   └── client.py        # IMAP/SMTP email
├── hosting/
│   └── server.py        # Local aiohttp server
└── oauth_manager/
    └── manager.py       # OAuth flows
```

## Quick Start

**Windows:**
```
install-windows.bat
```

**Mac/Linux:**
```bash
chmod +x run.sh && ./run.sh
```

**Manual:**
```bash
pip install PySide6 requests python-dotenv playwright
playwright install chromium
python src/main.py
```

## API Keys

Sentience is BYOK (Bring Your Own Key). Open **Settings** (Ctrl+,):

| Provider | Free? | Where to get |
|----------|-------|--------------|
| Groq | ✅ Free tier | console.groq.com |
| Ollama | ✅ Local/free | ollama.com |
| OpenAI | ❌ Paid | platform.openai.com |
| Anthropic | ❌ Paid | console.anthropic.com |

## Features

### Core
- **Multi-provider AI** — Groq, OpenAI, Anthropic, Ollama (local)
- **Streaming responses** — tokens appear as they're generated
- **Tool use** — AI can call tools mid-conversation (read file, run command, etc.)
- **BYOK settings** — switch providers/models without restart

### Editor
- Syntax highlighting (Python, JS/TS, more)
- Multi-tab editor with auto-indent
- File browser with color-coded file tree
- Open/save from file system

### Terminal
- Integrated shell panel (bash)
- Command history
- Real process execution via QProcess

### Memory
- Every conversation persisted to SQLite
- **RAG recall** — AI searches past conversations and notes automatically
- **Obsidian-style notes** — `[[wikilinks]]`, tags, importance scores
- **Smart compression** — older messages summarized to fit context window
- Session history browser

### Browser Automation
- Navigate, click, type, screenshot
- DuckDuckGo web search
- JavaScript execution
- Runs headless by default

### Skills System
Built-in skills (extensible via `~/.sentience/skills/*.py`):
- `web_search` — DuckDuckGo search
- `calculator` — Safe math eval (AST whitelist, no injection possible)
- `git` — status, diff, log, branch
- `note` — save/recall notes
- `timer` — set countdowns
- `code_review` — trigger AI code review

Add your own skill by dropping a `.py` file in `~/.sentience/skills/`.

### Context Compression
Automatic multi-strategy compression keeps conversations within any model's context window:
1. **None** — fits as-is
2. **Sliding window** — keeps most recent turns
3. **Importance filter** — scores and keeps high-signal messages
4. **Hierarchical summary** — compresses old turns into a summary block

## Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| Ctrl+Enter | Send message |
| Ctrl+N | New file |
| Ctrl+O | Open file |
| Ctrl+S | Save file |
| Ctrl+, | Settings |
| Ctrl+Shift+N | New conversation |

## Building a Windows EXE

```bash
pip install pyinstaller
pyinstaller Sentience.spec
# Output: dist/Sentience/Sentience.exe
```

## Adding Custom Skills

```python
# ~/.sentience/skills/my_skill.py
from skills.registry import Skill

class WeatherSkill(Skill):
    name = "weather"
    description = "Get current weather"
    triggers = ["weather", "temperature", "forecast"]
    icon = "🌤️"

    async def execute(self, query, context=None):
        # Your logic here
        return {"success": True, "result": "Sunny, 22°C"}
```

Sentience hot-loads skills from `~/.sentience/skills/` at startup. Use **Tools → Skills Manager** to see loaded skills.

## Data Storage

All data lives in `~/.sentience/`:
```
~/.sentience/
├── memory.db      # SQLite: conversations, notes, embeddings
├── settings.json  # Provider/model/workspace config
└── skills/        # Custom skill .py files
```
