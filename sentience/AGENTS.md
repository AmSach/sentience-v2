# Sentience-v2 — Local AI Computer

## What This Is
A full-featured desktop AI assistant like Cursor/Zo/Claude Code/Jarvis — runs 100% locally on the user's machine with BYOK support.

**Location:** `/home/workspace/Projects/Sentience-v2/sentience/`

## Architecture

```
sentience/
├── src/
│   ├── main.py              # PySide6 GUI, AI client, tool router
│   ├── browser/             # Playwright automation (7 tools)
│   ├── compression/          # Context window compression engine
│   ├── email_agent/         # IMAP/SMTP email (3 tools)
│   ├── hosting/             # Local aiohttp web server
│   ├── memory/               # Obsidian-like graph + RAG engine
│   ├── oauth_manager/        # OAuth2 flows (Google, GitHub, Notion, Linear)
│   ├── skills/               # Pluggable skill system (2 tools)
│   └── voice/                # Speech recognition + TTS (3 tools)
├── requirements.txt          # Python dependencies
├── Sentience.spec            # PyInstaller spec
├── run.sh                    # Linux/macOS launcher
└── install-windows.bat       # Windows installer
```

## Module Status

| Module | Status | Tools | Notes |
|--------|--------|-------|-------|
| `main.py` | ✅ Working | - | PySide6 GUI, Groq/OpenAI/Anthropic/Ollama |
| `browser/automation` | ✅ Working | 7 | Playwright-based, graceful fallback |
| `compression/engine` | ✅ Working | - | TF-IDF + sentence-transformers fallback |
| `email_agent/client` | ✅ Working | 3 | IMAP/SMTP + OAuth2 |
| `hosting/server` | ✅ Working | - | aiohttp local web server |
| `memory/engine` | ✅ Working | - | SQLite + RAG + wikilinks |
| `oauth_manager/manager` | ✅ Working | - | Google/GitHub/Notion/Linear |
| `skills/registry` | ✅ Working | 2 | Skill loader + executor |
| `voice/controller` | ✅ Working | 3 | Speech recognition + TTS |

## Test Results (All Passed)

- **memory/engine**: 32 edge case tests ✓
- **compression/engine**: 18 edge case tests ✓ (fixed: `_importance_filter` with `min_recent > len(messages)`)
- **browser/automation**: 7 tool tests ✓
- **skills/registry**: 3 tests ✓
- **voice/controller**: 3 tests ✓
- **email_agent/client**: 3 tests ✓
- **oauth_manager/manager**: 4 tests ✓
- **hosting/server**: 5 tests ✓

## Known Issues

1. **PyInstaller build on Windows** — requires Python to be pre-installed. Use Nuitka instead.
2. **Voice requires `SpeechRecognition` and `pyttsx3`** — `pip install SpeechRecognition pyttsx3`
3. **Browser requires `playwright`** — `pip install playwright && playwright install chromium`

## Installation

```bash
cd /home/workspace/Projects/Sentience-v2/sentience
pip install -r requirements.txt
playwright install chromium  # optional, for browser automation
python src/main.py
```

## Development Rules

When working on this project, follow the sentience-v2 rule:
- Make ONE small change at a time
- Test IMMEDIATELY after each edit  
- Test at least 2 edge cases per change
- Clone repos one at a time, test standalone, then integrate
- Don't leave edits half-done
- Don't push untested code

## Next Steps (Priority Order)

1. **Windows EXE** — Use Nuitka instead of PyInstaller
2. **QScintilla** — Add syntax highlighting to code editor
3. **Real terminal** — Integrate ptyprocess + pyte
4. **MCP Server** — Add MCP Python SDK
5. **Whisper integration** — For voice input
6. **Neo4j memory** — Upgrade from SQLite to graph memory

## Reference Repos to Study

1. `git clone https://github.com/zengjixiang-ai/witsy` — BYOK, Ollama local, RAG, voice, plugins
2. `git clone https://github.com/neo4j-labs/agent-memory` — Graph memory for AI agents
3. `git clone https://github.com/microsoft/playwright` — Browser automation
4. `git clone https://github.com/openai/whisper` — Speech recognition
5. `git clone https://github.com/guanyang/antigravity-skills` — Skill system format
6. `git clone https://github.com/modelcontextprotocol/python-sdk` — MCP server
7. `git clone https://github.com/Erriez/pyside6-nuitka-deployment` — Windows EXE build