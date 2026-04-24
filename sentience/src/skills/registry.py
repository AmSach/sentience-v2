#!/usr/bin/env python3
"""
Sentience Skills System
Zo-style modular skills: load from .py files, hot-reload, trigger matching,
built-in skills for common tasks.
"""
import importlib.util
import inspect
import json
import threading
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional, List, Dict, Any, Callable
from datetime import datetime


# ─────────────────────────────────────────────
# Base Skill
# ─────────────────────────────────────────────
class Skill(ABC):
    name: str = "unnamed"
    description: str = "No description"
    version: str = "1.0.0"
    author: str = "Unknown"
    triggers: List[str] = []
    icon: str = "🔧"

    def __init__(self, context: Dict = None):
        self.context = context or {}
        self.enabled = True
        self._exec_count = 0
        self._last_used: Optional[str] = None

    def can_handle(self, query: str) -> bool:
        if not self.enabled or not self.triggers:
            return False
        q = query.lower()
        return any(t.lower() in q for t in self.triggers)

    @abstractmethod
    async def execute(self, query: str, context: Dict = None) -> Dict:
        ...

    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "author": self.author,
            "triggers": self.triggers,
            "icon": self.icon,
            "enabled": self.enabled,
            "exec_count": self._exec_count,
            "last_used": self._last_used,
        }


# ─────────────────────────────────────────────
# Built-in Skills
# ─────────────────────────────────────────────
class WebSearchSkill(Skill):
    name = "web_search"
    description = "Search the web using DuckDuckGo"
    triggers = ["search", "look up", "find online", "google", "web search"]
    icon = "🔍"

    async def execute(self, query: str, context: Dict = None) -> Dict:
        try:
            from browser.automation import get_browser, PLAYWRIGHT_AVAILABLE
            if not PLAYWRIGHT_AVAILABLE:
                return {"success": False, "error": "Playwright not installed. Run: pip install playwright && playwright install chromium"}
            b = get_browser()
            if not b._started:
                result = b.start_sync()
                if not result["success"]:
                    return result
            return b.search(query)
        except Exception as e:
            return {"success": False, "error": str(e)}


class CodeReviewSkill(Skill):
    name = "code_review"
    description = "Review code for bugs, style, and improvements"
    triggers = ["review", "check code", "code review", "audit", "analyze code"]
    icon = "🔍"

    async def execute(self, query: str, context: Dict = None) -> Dict:
        code = context.get("selected_code", "") if context else ""
        return {
            "success": True,
            "prompt_injection": f"Please review the following code:\n\n```\n{code}\n```\n\nCheck for: bugs, security issues, performance, style.",
        }


class GitSkill(Skill):
    name = "git"
    description = "Git operations: status, diff, commit, push, pull"
    triggers = ["git", "commit", "push", "pull", "branch", "diff", "status"]
    icon = "🌿"

    async def execute(self, query: str, context: Dict = None) -> Dict:
        import subprocess
        workspace = (context or {}).get("workspace", ".")
        cmd_map = {
            "status": ["git", "status"],
            "diff": ["git", "diff"],
            "log": ["git", "log", "--oneline", "-10"],
            "branch": ["git", "branch", "-a"],
        }
        for keyword, cmd in cmd_map.items():
            if keyword in query.lower():
                try:
                    result = subprocess.run(cmd, capture_output=True, text=True, cwd=workspace)
                    return {"success": True, "output": result.stdout or result.stderr}
                except Exception as e:
                    return {"success": False, "error": str(e)}
        return {"success": False, "error": "Unrecognized git command"}


class CalculatorSkill(Skill):
    name = "calculator"
    description = "Evaluate mathematical expressions"
    triggers = ["calculate", "compute", "math", "=?", "how much is", "what is"]
    icon = "🧮"

    async def execute(self, query: str, context: Dict = None) -> Dict:
        import re, ast, operator
        # Strip everything except math chars
        expr = re.sub(r'[^0-9+\-*/().\s^]', '', query).strip()
        if not expr:
            return {"success": False, "error": "No math expression found"}
        # Whitelist-based safe eval using AST
        _ops = {
            ast.Add: operator.add, ast.Sub: operator.sub,
            ast.Mult: operator.mul, ast.Div: operator.truediv,
            ast.Pow: operator.pow, ast.USub: operator.neg,
            ast.UAdd: operator.pos,
        }
        def _safe(node):
            if isinstance(node, ast.Constant):
                return node.value
            if isinstance(node, ast.BinOp):
                op = _ops.get(type(node.op))
                if op is None:
                    raise ValueError(f"Unsupported op: {node.op}")
                return op(_safe(node.left), _safe(node.right))
            if isinstance(node, ast.UnaryOp):
                op = _ops.get(type(node.op))
                if op is None:
                    raise ValueError(f"Unsupported op: {node.op}")
                return op(_safe(node.operand))
            raise ValueError(f"Unsupported node: {type(node)}")
        try:
            result = _safe(ast.parse(expr, mode='eval').body)
            return {"success": True, "result": result, "expression": expr}
        except ZeroDivisionError:
            return {"success": False, "error": "Division by zero"}
        except Exception as e:
            return {"success": False, "error": str(e)}


class NoteSkill(Skill):
    name = "note"
    description = "Create and search Obsidian-style notes"
    triggers = ["note", "remember this", "save note", "write down", "recall"]
    icon = "📝"

    async def execute(self, query: str, context: Dict = None) -> Dict:
        from memory.engine import get_memory_engine
        mem = get_memory_engine()

        if any(t in query.lower() for t in ["note", "remember", "save", "write"]):
            content = query
            nid = mem.memorize(content, source="note", importance=0.8)
            return {"success": True, "message": f"Note saved (id: {nid})"}
        elif "recall" in query.lower() or "find" in query.lower():
            results = mem.recall(query, top_k=5)
            return {"success": True, "results": results}
        return {"success": False, "error": "Unclear note command"}


class TimerSkill(Skill):
    name = "timer"
    description = "Set timers and reminders"
    triggers = ["timer", "remind me", "in N minutes", "alarm", "countdown"]
    icon = "⏱️"

    async def execute(self, query: str, context: Dict = None) -> Dict:
        import re
        match = re.search(r'(\d+)\s*(minute|second|hour|min|sec|hr)', query.lower())
        if not match:
            return {"success": False, "error": "Could not parse time duration"}

        amount = int(match.group(1))
        unit = match.group(2)
        multiplier = {"second": 1, "sec": 1, "minute": 60, "min": 60, "hour": 3600, "hr": 3600}
        seconds = amount * multiplier.get(unit, 60)

        def _callback():
            time.sleep(seconds)
            # Emit signal back to GUI via context callback
            cb = (context or {}).get("notify_callback")
            if cb:
                cb(f"⏱️ Timer done: {amount} {unit}(s)")

        threading.Thread(target=_callback, daemon=True).start()
        return {"success": True, "message": f"Timer set for {amount} {unit}(s)"}


# ─────────────────────────────────────────────
# Registry
# ─────────────────────────────────────────────
BUILTIN_SKILLS = [
    WebSearchSkill,
    CodeReviewSkill,
    GitSkill,
    CalculatorSkill,
    NoteSkill,
    TimerSkill,
]


class SkillRegistry:
    """Load, manage, and dispatch skills."""

    def __init__(self, skills_dir: Path = None):
        self.skills_dir = skills_dir or (Path.home() / ".sentience" / "skills")
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        self._skills: Dict[str, Skill] = {}
        self._lock = threading.Lock()
        self._load_builtins()
        self._load_from_disk()

    def _load_builtins(self):
        for SkillClass in BUILTIN_SKILLS:
            instance = SkillClass()
            self._skills[instance.name] = instance

    def _load_from_disk(self):
        """Hot-load .py skill files from skills directory."""
        for path in self.skills_dir.glob("*.py"):
            try:
                self._load_file(path)
            except Exception as e:
                print(f"[Skills] Failed to load {path.name}: {e}")

    def _load_file(self, path: Path):
        spec = importlib.util.spec_from_file_location(path.stem, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        for name, obj in inspect.getmembers(module, inspect.isclass):
            if issubclass(obj, Skill) and obj is not Skill:
                try:
                    instance = obj()
                    with self._lock:
                        self._skills[instance.name] = instance
                    print(f"[Skills] Loaded: {instance.name}")
                except Exception as e:
                    print(f"[Skills] Error instantiating {name}: {e}")

    def reload(self):
        """Hot-reload all skills from disk."""
        self._load_from_disk()

    def register(self, skill: Skill) -> bool:
        with self._lock:
            self._skills[skill.name] = skill
        return True

    def unregister(self, name: str):
        with self._lock:
            self._skills.pop(name, None)

    def get(self, name: str) -> Optional[Skill]:
        return self._skills.get(name)

    def list_skills(self) -> List[Dict]:
        return [s.to_dict() for s in self._skills.values()]

    def find_for_query(self, query: str) -> Optional[Skill]:
        """Find best skill for a query."""
        for skill in self._skills.values():
            if skill.can_handle(query):
                return skill
        return None

    async def execute(self, skill_name: str, query: str, context: Dict = None) -> Dict:
        skill = self._skills.get(skill_name)
        if not skill:
            return {"success": False, "error": f"Skill not found: {skill_name}"}
        if not skill.enabled:
            return {"success": False, "error": f"Skill disabled: {skill_name}"}
        try:
            skill._exec_count += 1
            skill._last_used = datetime.utcnow().isoformat()
            return await skill.execute(query, context)
        except Exception as e:
            return {"success": False, "error": str(e)}

    def toggle(self, name: str) -> Dict:
        skill = self._skills.get(name)
        if not skill:
            return {"success": False, "error": "Not found"}
        skill.enabled = not skill.enabled
        return {"success": True, "enabled": skill.enabled}

    def install_from_url(self, url: str) -> Dict:
        """Download and install a skill from URL."""
        try:
            import urllib.request
            filename = url.split("/")[-1]
            if not filename.endswith(".py"):
                filename += ".py"
            dest = self.skills_dir / filename
            urllib.request.urlretrieve(url, dest)
            self._load_file(dest)
            return {"success": True, "message": f"Installed: {filename}"}
        except Exception as e:
            return {"success": False, "error": str(e)}


# ─────────────────────────────────────────────
# Tool definitions
# ─────────────────────────────────────────────
SKILL_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "skill_execute",
            "description": "Execute a named skill",
            "parameters": {
                "type": "object",
                "properties": {
                    "skill_name": {"type": "string", "description": "Name of the skill"},
                    "query": {"type": "string", "description": "Query/command for the skill"}
                },
                "required": ["skill_name", "query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "skill_list",
            "description": "List all available skills",
            "parameters": {"type": "object", "properties": {}}
        }
    },
]


# ─────────────────────────────────────────────
# Singleton
# ─────────────────────────────────────────────
_registry: Optional[SkillRegistry] = None


def get_skill_registry() -> SkillRegistry:
    global _registry
    if _registry is None:
        _registry = SkillRegistry()
    return _registry


def execute_skill_tool(name: str, args: Dict) -> Dict:
    import asyncio
    reg = get_skill_registry()
    if name == "skill_list":
        return {"success": True, "skills": reg.list_skills()}
    if name == "skill_execute":
        skill_name = args.get("skill_name", "")
        query = args.get("query", "")
        try:
            # Run in a new event loop safely (called from Qt thread)
            loop = asyncio.new_event_loop()
            try:
                return loop.run_until_complete(reg.execute(skill_name, query))
            finally:
                loop.close()
        except RuntimeError as e:
            # Already-running loop (shouldn't happen in Qt thread but handle gracefully)
            return {"success": False, "error": f"Event loop error: {e}"}
    return {"success": False, "error": f"Unknown skill tool: {name}"}
