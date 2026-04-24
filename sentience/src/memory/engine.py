#!/usr/bin/env python3
"""
Sentience Memory Engine
Obsidian-like graph memory + RAG with local SQLite vector store.
No external vector DB required — pure Python with numpy similarity.
"""
import json
import math
import sqlite3
import hashlib
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple
from dataclasses import dataclass, asdict

# Optional: use sentence-transformers for real embeddings
try:
    from sentence_transformers import SentenceTransformer
    _EMBED_MODEL = SentenceTransformer("all-MiniLM-L6-v2")
    REAL_EMBEDDINGS = True
except ImportError:
    REAL_EMBEDDINGS = False

try:
    import numpy as np
    NUMPY_AVAILABLE = True
except ImportError:
    NUMPY_AVAILABLE = False


# ─────────────────────────────────────────────
# Simple TF-IDF fallback embedding
# ─────────────────────────────────────────────
def _tfidf_embed(text: str, vocab_size: int = 512) -> List[float]:
    """Deterministic bag-of-words embedding for when numpy/transformers unavailable."""
    tokens = re.findall(r'\b\w+\b', text.lower())
    vec = [0.0] * vocab_size
    for tok in tokens:
        h = int(hashlib.md5(tok.encode()).hexdigest(), 16) % vocab_size
        vec[h] += 1.0
    # Normalize
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


def _embed(text: str) -> List[float]:
    if REAL_EMBEDDINGS:
        return _EMBED_MODEL.encode(text).tolist()
    return _tfidf_embed(text)


def _cosine(a: List[float], b: List[float]) -> float:
    if NUMPY_AVAILABLE:
        import numpy as np
        an, bn = np.array(a), np.array(b)
        denom = np.linalg.norm(an) * np.linalg.norm(bn)
        return float(np.dot(an, bn) / denom) if denom else 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(x * x for x in b)) or 1.0
    return dot / (na * nb)


# ─────────────────────────────────────────────
# Data models
# ─────────────────────────────────────────────
@dataclass
class MemoryNode:
    id: str
    content: str
    summary: str
    tags: List[str]
    source: str          # "conversation" | "file" | "note" | "web"
    timestamp: str
    embedding: List[float]
    links: List[str]     # IDs of linked nodes
    importance: float    # 0.0 – 1.0

    def to_dict(self) -> Dict:
        d = asdict(self)
        d["embedding"] = json.dumps(d["embedding"])
        d["tags"] = json.dumps(d["tags"])
        d["links"] = json.dumps(d["links"])
        return d

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "MemoryNode":
        d = dict(row)
        d["embedding"] = json.loads(d["embedding"])
        d["tags"] = json.loads(d["tags"])
        d["links"] = json.loads(d["links"])
        return cls(**d)


@dataclass
class ConversationEntry:
    id: str
    session_id: str
    role: str
    content: str
    timestamp: str
    token_count: int
    compressed: bool
    summary: Optional[str]


# ─────────────────────────────────────────────
# Core Engine
# ─────────────────────────────────────────────
class MemoryEngine:
    """
    Sentience memory: persistent conversation history, semantic search,
    note graph (Obsidian-style wikilinks), and context compression.
    """

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    # ── Schema ──────────────────────────────
    def _init_schema(self):
        c = self._conn
        c.executescript("""
            CREATE TABLE IF NOT EXISTS memory_nodes (
                id          TEXT PRIMARY KEY,
                content     TEXT NOT NULL,
                summary     TEXT NOT NULL DEFAULT '',
                tags        TEXT NOT NULL DEFAULT '[]',
                source      TEXT NOT NULL DEFAULT 'conversation',
                timestamp   TEXT NOT NULL,
                embedding   TEXT NOT NULL DEFAULT '[]',
                links       TEXT NOT NULL DEFAULT '[]',
                importance  REAL NOT NULL DEFAULT 0.5
            );

            CREATE TABLE IF NOT EXISTS conversations (
                id          TEXT PRIMARY KEY,
                session_id  TEXT NOT NULL,
                role        TEXT NOT NULL,
                content     TEXT NOT NULL,
                timestamp   TEXT NOT NULL,
                token_count INTEGER NOT NULL DEFAULT 0,
                compressed  INTEGER NOT NULL DEFAULT 0,
                summary     TEXT
            );

            CREATE TABLE IF NOT EXISTS sessions (
                id          TEXT PRIMARY KEY,
                title       TEXT NOT NULL DEFAULT 'New Chat',
                created_at  TEXT NOT NULL,
                updated_at  TEXT NOT NULL,
                token_total INTEGER NOT NULL DEFAULT 0
            );

            CREATE INDEX IF NOT EXISTS idx_mem_source  ON memory_nodes(source);
            CREATE INDEX IF NOT EXISTS idx_conv_session ON conversations(session_id);
            CREATE INDEX IF NOT EXISTS idx_conv_ts     ON conversations(timestamp);
        """)
        c.commit()

    # ── Sessions ────────────────────────────
    def create_session(self, title: str = "New Chat") -> str:
        sid = hashlib.sha256(f"{datetime.utcnow().isoformat()}".encode()).hexdigest()[:16]
        now = datetime.utcnow().isoformat()
        with self._lock:
            self._conn.execute(
                "INSERT INTO sessions VALUES (?,?,?,?,?)",
                (sid, title, now, now, 0)
            )
            self._conn.commit()
        return sid

    def list_sessions(self) -> List[Dict]:
        rows = self._conn.execute(
            "SELECT * FROM sessions ORDER BY updated_at DESC LIMIT 100"
        ).fetchall()
        return [dict(r) for r in rows]

    def rename_session(self, sid: str, title: str):
        with self._lock:
            self._conn.execute(
                "UPDATE sessions SET title=?, updated_at=? WHERE id=?",
                (title, datetime.utcnow().isoformat(), sid)
            )
            self._conn.commit()

    def delete_session(self, sid: str):
        with self._lock:
            self._conn.execute("DELETE FROM conversations WHERE session_id=?", (sid,))
            self._conn.execute("DELETE FROM sessions WHERE id=?", (sid,))
            self._conn.commit()

    # ── Conversation storage ─────────────────
    def add_message(self, session_id: str, role: str, content: str) -> str:
        mid = hashlib.sha256(f"{session_id}{role}{content}{datetime.utcnow()}".encode()).hexdigest()[:24]
        tokens = len(content.split())  # Rough estimate
        now = datetime.utcnow().isoformat()
        with self._lock:
            self._conn.execute(
                "INSERT INTO conversations VALUES (?,?,?,?,?,?,?,?)",
                (mid, session_id, role, content, now, tokens, 0, None)
            )
            self._conn.execute(
                "UPDATE sessions SET updated_at=?, token_total=token_total+? WHERE id=?",
                (now, tokens, session_id)
            )
            self._conn.commit()

        # Auto-memorize important assistant responses
        if role == "assistant" and tokens > 50:
            self._auto_memorize(content, session_id)

        return mid

    def get_messages(self, session_id: str, limit: int = 100) -> List[Dict]:
        rows = self._conn.execute(
            "SELECT * FROM conversations WHERE session_id=? ORDER BY timestamp ASC LIMIT ?",
            (session_id, limit)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_context_window(self, session_id: str, max_tokens: int = 8000) -> List[Dict[str, str]]:
        """
        Returns messages fitting in max_tokens, with smart compression for older messages.
        Recent messages kept verbatim; older ones use summaries.
        """
        rows = self._conn.execute(
            "SELECT * FROM conversations WHERE session_id=? ORDER BY timestamp DESC LIMIT 200",
            (session_id,)
        ).fetchall()
        rows = list(reversed(rows))

        result = []
        total = 0
        for row in reversed(rows):
            tokens = row["token_count"]
            if total + tokens > max_tokens and len(result) > 4:
                # Use summary if available
                if row["summary"]:
                    result.insert(0, {
                        "role": row["role"],
                        "content": f"[Compressed] {row['summary']}"
                    })
                    total += len(row["summary"].split())
                # Skip if no summary and budget exceeded
                break
            result.insert(0, {"role": row["role"], "content": row["content"]})
            total += tokens

        return result

    # ── Memory nodes (RAG) ───────────────────
    def memorize(self, content: str, source: str = "note",
                 tags: List[str] = None, summary: str = "",
                 importance: float = 0.5) -> str:
        nid = hashlib.sha256(content.encode()).hexdigest()[:24]
        emb = _embed(content)
        tags = tags or _extract_tags(content)
        links = _extract_wikilinks(content)

        node = MemoryNode(
            id=nid,
            content=content,
            summary=summary or content[:200],
            tags=tags,
            source=source,
            timestamp=datetime.utcnow().isoformat(),
            embedding=emb,
            links=links,
            importance=importance,
        )
        d = node.to_dict()
        with self._lock:
            self._conn.execute("""
                INSERT OR REPLACE INTO memory_nodes
                VALUES (:id,:content,:summary,:tags,:source,:timestamp,:embedding,:links,:importance)
            """, d)
            self._conn.commit()
        return nid

    def recall(self, query: str, top_k: int = 5, source_filter: str = None,
               min_score: float = 0.3) -> List[Dict]:
        """Semantic search over memory nodes."""
        q_emb = _embed(query)

        where = "WHERE 1=1"
        params: List = []
        if source_filter:
            where += " AND source=?"
            params.append(source_filter)

        rows = self._conn.execute(
            f"SELECT * FROM memory_nodes {where}", params
        ).fetchall()

        scored = []
        for row in rows:
            node_emb = json.loads(row["embedding"])
            if not node_emb:
                continue
            score = _cosine(q_emb, node_emb)
            if score >= min_score:
                scored.append((score, dict(row)))

        scored.sort(key=lambda x: x[0], reverse=True)
        results = []
        for score, d in scored[:top_k]:
            d["score"] = round(score, 4)
            d.pop("embedding", None)
            d["tags"] = json.loads(d["tags"])
            d["links"] = json.loads(d["links"])
            results.append(d)
        return results

    def get_all_nodes(self) -> List[Dict]:
        """Return all nodes for graph visualization."""
        rows = self._conn.execute(
            "SELECT id, summary, tags, source, timestamp, links, importance FROM memory_nodes"
        ).fetchall()
        result = []
        for row in rows:
            d = dict(row)
            d["tags"] = json.loads(d["tags"])
            d["links"] = json.loads(d["links"])
            result.append(d)
        return result

    def get_node(self, nid: str) -> Optional[Dict]:
        row = self._conn.execute(
            "SELECT * FROM memory_nodes WHERE id=?", (nid,)
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        d.pop("embedding", None)
        d["tags"] = json.loads(d["tags"])
        d["links"] = json.loads(d["links"])
        return d

    def delete_node(self, nid: str):
        with self._lock:
            self._conn.execute("DELETE FROM memory_nodes WHERE id=?", (nid,))
            self._conn.commit()

    def search_notes(self, query: str) -> List[Dict]:
        """Full-text search over note content."""
        like = f"%{query}%"
        rows = self._conn.execute(
            "SELECT id, summary, source, timestamp, importance FROM memory_nodes "
            "WHERE content LIKE ? OR summary LIKE ? ORDER BY importance DESC LIMIT 20",
            (like, like)
        ).fetchall()
        return [dict(r) for r in rows]

    # ── Context compression ──────────────────
    def compress_session(self, session_id: str, keep_recent: int = 10) -> int:
        """
        Compress old messages by replacing content with summaries.
        Returns number of messages compressed.
        """
        rows = self._conn.execute(
            "SELECT * FROM conversations WHERE session_id=? AND compressed=0 ORDER BY timestamp ASC",
            (session_id,)
        ).fetchall()

        if len(rows) <= keep_recent:
            return 0

        to_compress = rows[:-keep_recent]
        compressed = 0
        for row in to_compress:
            summary = _naive_summarize(row["content"])
            with self._lock:
                self._conn.execute(
                    "UPDATE conversations SET compressed=1, summary=? WHERE id=?",
                    (summary, row["id"])
                )
            compressed += 1

        with self._lock:
            self._conn.commit()
        return compressed

    def get_memory_stats(self) -> Dict:
        nodes = self._conn.execute("SELECT COUNT(*) as n FROM memory_nodes").fetchone()["n"]
        sessions = self._conn.execute("SELECT COUNT(*) as n FROM sessions").fetchone()["n"]
        messages = self._conn.execute("SELECT COUNT(*) as n FROM conversations").fetchone()["n"]
        return {
            "memory_nodes": nodes,
            "sessions": sessions,
            "total_messages": messages,
            "embeddings_type": "sentence-transformers" if REAL_EMBEDDINGS else "tfidf",
        }

    # ── Private helpers ──────────────────────
    def _auto_memorize(self, content: str, session_id: str):
        """Automatically memorize high-value assistant responses."""
        # Only memorize if content contains factual signals
        signals = ["because", "the reason", "you can", "to do this", "note that",
                   "important", "remember", "key point", "```"]
        text_lower = content.lower()
        if any(s in text_lower for s in signals):
            self.memorize(content, source="conversation",
                         importance=0.7, summary=content[:150])

    def close(self):
        self._conn.close()


# ─────────────────────────────────────────────
# Utilities
# ─────────────────────────────────────────────
def _extract_tags(text: str) -> List[str]:
    """Extract hashtags and key topics."""
    hashtags = re.findall(r'#(\w+)', text)
    # Simple keyword extraction: most frequent non-stopwords
    stopwords = {"the", "a", "an", "is", "in", "it", "to", "and", "or",
                 "of", "for", "on", "with", "this", "that", "be", "are",
                 "was", "were", "have", "has", "do", "does", "can", "will"}
    tokens = re.findall(r'\b[a-z]{4,}\b', text.lower())
    freq: Dict[str, int] = {}
    for tok in tokens:
        if tok not in stopwords:
            freq[tok] = freq.get(tok, 0) + 1
    keywords = sorted(freq, key=lambda k: freq[k], reverse=True)[:5]
    return list(set(hashtags + keywords))


def _extract_wikilinks(text: str) -> List[str]:
    """Extract [[wikilinks]] from text."""
    return re.findall(r'\[\[([^\]]+)\]\]', text)


def _naive_summarize(text: str, max_words: int = 40) -> str:
    """Naive extractive summary: first 40 words."""
    words = text.split()
    return " ".join(words[:max_words]) + ("..." if len(words) > max_words else "")


# ─────────────────────────────────────────────
# Singleton
# ─────────────────────────────────────────────
_engine: Optional[MemoryEngine] = None
_engine_path: Optional[Path] = None

def get_memory_engine(db_path: Path = None) -> MemoryEngine:
    global _engine, _engine_path
    if db_path is None:
        db_path = Path.home() / ".sentience" / "memory.db"
    db_path = Path(db_path)
    # Re-initialize if path changed (e.g. during testing or workspace switch)
    if _engine is None or (_engine_path is not None and _engine_path != db_path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        _engine = MemoryEngine(db_path)
        _engine_path = db_path
    return _engine
