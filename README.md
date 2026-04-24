# Sentience v3.0 — Local AI Computer

A full-featured desktop AI assistant like Cursor/Zo, running 100% locally on your machine.

## Features

- **🎨 Full GUI** — PySide6 dark theme, VS Code-inspired layout
- **🤖 Multi-Provider AI** — Groq, OpenAI, Anthropic, Ollama (BYOK)
- **📝 Code Editor** — Syntax highlighting, file browser, integrated terminal
- **🌐 Browser Automation** — Playwright-powered web browsing & scraping
- **💾 Memory Engine** — Obsidian-style graph memory + semantic RAG (SQLite)
- **🗜️ Context Compression** — Fits any model's context window
- **📧 Email Integration** — IMAP/SMTP email client with OAuth
- **🔊 Voice** — Speech recognition + TTS
- **⚡ Skills System** — Pluggable, hot-reload skills
- **🌐 Local Hosting** — Serve websites/APIs from your machine
- **🔑 OAuth Manager** — Google, GitHub, Notion, Linear integration

## Quick Start

1. Extract the ZIP
2. Double-click `install.bat` (wait ~5 min)
3. Double-click `run.bat`

Or if Python is already installed:
```bash
pip install -r requirements.txt
playwright install chromium
python sentience_app.py
```

## First-Time Setup

1. Get a free API key from [console.groq.com](https://console.groq.com)
2. Launch Sentience
3. Go to Settings (gear icon)
4. Paste your API key
5. Choose your model (Llama is free on Groq)

## Project Structure

```
sentience/
├── src/
│   ├── main.py              # Main application entry
│   ├── browser/             # Playwright browser automation
│   ├── compression/         # Context window compression
│   ├── email_agent/         # IMAP/SMTP email
│   ├── hosting/             # Local web server
│   ├── memory/              # Memory engine + RAG
│   ├── oauth_manager/       # OAuth integrations
│   ├── skills/              # Skill registry
│   └── voice/               # Voice recognition/TTS
├── skills/                  # Skill definitions (Markdown)
├── requirements.txt
├── install.bat              # Auto-installer for Windows
└── run.bat                 # Launcher
```

## Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| Ctrl+N | New file |
| Ctrl+S | Save file |
| Ctrl+, | Settings |
| Ctrl+Enter | Send message |
| F1 | Toggle file browser |
| F2 | Toggle terminal |

## Supported Models

### Free Tier
- **Groq**: Llama 3.3 70B, Llama 3.1 70B, Mixtral 8x7B
- **Ollama**: Llama 3.2, Mistral, Codellama (local)

### Paid
- OpenAI: GPT-4o, GPT-4o-mini
- Anthropic: Claude 3.5 Sonnet, Claude 3 Opus

## Requirements

- Python 3.10+
- 4GB RAM minimum
- Windows 10/11 or macOS/Linux

## License

MIT — do whatever you want with it.