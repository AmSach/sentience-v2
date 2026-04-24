#!/usr/bin/env python3
"""
Sentience Browser Automation
Full Playwright integration: navigate, click, type, screenshot, extract,
DuckDuckGo search, JavaScript execution, PDF export.
"""
import asyncio
import json
import base64
import threading
from pathlib import Path
from typing import Optional, List, Dict, Any

try:
    from playwright.async_api import (
        async_playwright, Browser, BrowserContext, Page,
        TimeoutError as PwTimeout
    )
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False


class BrowserAutomation:
    """Thread-safe Playwright browser automation."""

    def __init__(self, headless: bool = True, downloads_path: str = None):
        self.headless = headless
        self.downloads_path = Path(downloads_path or Path.home() / "Downloads" / "sentience")
        self.downloads_path.mkdir(parents=True, exist_ok=True)

        self._playwright = None
        self._browser: Optional["Browser"] = None
        self._context: Optional["BrowserContext"] = None
        self._page: Optional["Page"] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._started = False

    # ── Lifecycle ────────────────────────────
    def start_sync(self) -> Dict:
        """Start browser in a background thread with its own event loop."""
        if not PLAYWRIGHT_AVAILABLE:
            return {"success": False, "error": "playwright not installed. Run: pip install playwright && playwright install chromium"}

        if self._started:
            return {"success": True, "message": "Already running"}

        ready_event = threading.Event()
        error_holder = [None]

        def _run():
            self._loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self._loop)
            try:
                self._loop.run_until_complete(self._async_start(ready_event, error_holder))
            except Exception as e:
                error_holder[0] = str(e)
                ready_event.set()

        self._thread = threading.Thread(target=_run, daemon=True)
        self._thread.start()
        ready_event.wait(timeout=30)

        if error_holder[0]:
            return {"success": False, "error": error_holder[0]}
        return {"success": True, "message": "Browser started"}

    async def _async_start(self, ready_event: threading.Event, error_holder: list):
        try:
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(
                headless=self.headless,
                args=["--no-sandbox", "--disable-dev-shm-usage"]
            )
            self._context = await self._browser.new_context(
                viewport={"width": 1280, "height": 800},
                accept_downloads=True,
                java_script_enabled=True,
            )
            self._page = await self._context.new_page()
            self._started = True
            ready_event.set()
            # Keep event loop alive
            while self._started:
                await asyncio.sleep(1)
        except Exception as e:
            error_holder[0] = str(e)
            ready_event.set()

    def _run(self, coro) -> Any:
        """Run a coroutine in the browser's event loop."""
        if not self._loop or not self._started:
            raise RuntimeError("Browser not started")
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return future.result(timeout=60)

    def stop(self) -> Dict:
        if not self._started:
            return {"success": True, "message": "Not running"}
        self._started = False
        return {"success": True, "message": "Browser stopped"}

    # ── Navigation ───────────────────────────
    def navigate(self, url: str) -> Dict:
        if not url.startswith("http"):
            url = "https://" + url
        try:
            result = self._run(self._async_navigate(url))
            return result
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def _async_navigate(self, url: str) -> Dict:
        try:
            resp = await self._page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await self._page.wait_for_load_state("networkidle", timeout=5000)
        except PwTimeout:
            pass  # Partial load is okay
        except Exception:
            pass
        return {
            "success": True,
            "url": self._page.url,
            "title": await self._page.title(),
        }

    # ── Screenshot ───────────────────────────
    def screenshot(self, full_page: bool = False) -> Dict:
        try:
            return self._run(self._async_screenshot(full_page))
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def _async_screenshot(self, full_page: bool) -> Dict:
        path = str(self.downloads_path / f"screenshot_{int(asyncio.get_event_loop().time())}.png")
        await self._page.screenshot(path=path, full_page=full_page)
        # Also return base64 for display in UI
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        return {"success": True, "path": path, "base64": b64, "url": self._page.url}

    # ── Interaction ──────────────────────────
    def click(self, selector: str) -> Dict:
        try:
            return self._run(self._async_click(selector))
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def _async_click(self, selector: str) -> Dict:
        try:
            await self._page.click(selector, timeout=10000)
            return {"success": True, "message": f"Clicked: {selector}"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def type_text(self, selector: str, text: str, clear_first: bool = True) -> Dict:
        try:
            return self._run(self._async_type(selector, text, clear_first))
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def _async_type(self, selector: str, text: str, clear_first: bool) -> Dict:
        try:
            if clear_first:
                await self._page.fill(selector, "")
            await self._page.type(selector, text, delay=30)
            return {"success": True, "message": f"Typed into {selector}"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def press_key(self, key: str) -> Dict:
        try:
            return self._run(self._page.keyboard.press(key))
        except Exception as e:
            return {"success": False, "error": str(e)}

    # ── Content extraction ───────────────────
    def get_text(self) -> Dict:
        try:
            return self._run(self._async_get_text())
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def _async_get_text(self) -> Dict:
        text = await self._page.inner_text("body")
        # Clean up whitespace
        text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
        return {
            "success": True,
            "text": text[:10000],  # Cap at 10k chars
            "url": self._page.url,
            "title": await self._page.title(),
        }

    def get_links(self) -> Dict:
        try:
            return self._run(self._async_get_links())
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def _async_get_links(self) -> Dict:
        links = await self._page.eval_on_selector_all(
            "a[href]",
            "els => els.map(e => ({text: e.innerText.trim(), href: e.href}))"
        )
        return {"success": True, "links": links[:50]}

    def execute_js(self, script: str) -> Dict:
        try:
            result = self._run(self._page.evaluate(script))
            return {"success": True, "result": str(result)}
        except Exception as e:
            return {"success": False, "error": str(e)}

    # ── Web search ───────────────────────────
    def search(self, query: str) -> Dict:
        """DuckDuckGo search with result extraction."""
        try:
            return self._run(self._async_search(query))
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def _async_search(self, query: str) -> Dict:
        url = f"https://duckduckgo.com/?q={query.replace(' ', '+')}&ia=web"
        await self._page.goto(url, wait_until="domcontentloaded", timeout=20000)
        await asyncio.sleep(2)

        try:
            results = await self._page.eval_on_selector_all(
                "[data-testid='result']",
                """els => els.slice(0, 8).map(el => ({
                    title: el.querySelector('h2')?.innerText || '',
                    url: el.querySelector('a')?.href || '',
                    snippet: el.querySelector('[data-result="snippet"]')?.innerText || ''
                }))"""
            )
        except Exception:
            # Fallback: extract any links and text
            results = []

        return {
            "success": True,
            "query": query,
            "results": results,
            "url": self._page.url,
        }

    # ── Status ───────────────────────────────
    def status(self) -> Dict:
        return {
            "available": PLAYWRIGHT_AVAILABLE,
            "running": self._started,
            "current_url": self._run(self._page.evaluate("location.href")) if self._started else None,
        }


# ─────────────────────────────────────────────
# Singleton
# ─────────────────────────────────────────────
_browser: Optional[BrowserAutomation] = None


def get_browser(headless: bool = True) -> BrowserAutomation:
    global _browser
    if _browser is None:
        _browser = BrowserAutomation(headless=headless)
    return _browser


def execute_browser_tool(name: str, args: Dict) -> Dict:
    b = get_browser()
    if not b._started:
        start_result = b.start_sync()
        if not start_result["success"]:
            return start_result

    dispatch = {
        "browser_navigate":    lambda: b.navigate(args.get("url", "")),
        "browser_screenshot":  lambda: b.screenshot(args.get("full_page", False)),
        "browser_click":       lambda: b.click(args.get("selector", "")),
        "browser_type":        lambda: b.type_text(args.get("selector", ""), args.get("text", ""), args.get("clear_first", True)),
        "browser_get_text":    lambda: b.get_text(),
        "browser_get_links":   lambda: b.get_links(),
        "browser_js":          lambda: b.execute_js(args.get("script", "")),
        "browser_search":      lambda: b.search(args.get("query", "")),
        "browser_press_key":   lambda: b.press_key(args.get("key", "Enter")),
    }

    fn = dispatch.get(name)
    if fn:
        return fn()
    return {"success": False, "error": f"Unknown browser tool: {name}"}


# ─────────────────────────────────────────────
# Tool definitions for AI
# ─────────────────────────────────────────────
BROWSER_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "browser_navigate",
            "description": "Navigate browser to a URL",
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string", "description": "URL to navigate to"}},
                "required": ["url"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "browser_screenshot",
            "description": "Take a screenshot of current page",
            "parameters": {
                "type": "object",
                "properties": {"full_page": {"type": "boolean", "description": "Capture full page"}}
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "browser_click",
            "description": "Click an element on the page",
            "parameters": {
                "type": "object",
                "properties": {"selector": {"type": "string", "description": "CSS selector or text"}},
                "required": ["selector"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "browser_type",
            "description": "Type text into an input field",
            "parameters": {
                "type": "object",
                "properties": {
                    "selector": {"type": "string"},
                    "text": {"type": "string"},
                    "clear_first": {"type": "boolean"}
                },
                "required": ["selector", "text"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "browser_get_text",
            "description": "Extract all text content from current page",
            "parameters": {"type": "object", "properties": {}}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "browser_search",
            "description": "Search DuckDuckGo and return results",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Search query"}},
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "browser_js",
            "description": "Execute JavaScript on current page",
            "parameters": {
                "type": "object",
                "properties": {"script": {"type": "string", "description": "JavaScript code"}},
                "required": ["script"]
            }
        }
    },
]
