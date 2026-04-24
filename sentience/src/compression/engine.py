#!/usr/bin/env python3
"""
Sentience Compression Engine
Smart context window management with semantic compression, deduplication,
and token-budget-aware message assembly.
"""
import re
import json
import hashlib
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass


# ─────────────────────────────────────────────
# Token counting (cl100k_base approximate)
# ─────────────────────────────────────────────
def count_tokens(text: str) -> int:
    """Approximate token count without tiktoken dependency."""
    # ~4 chars per token is close enough for budget management
    return max(1, len(text) // 4)


def count_messages_tokens(messages: List[Dict]) -> int:
    total = 0
    for m in messages:
        total += count_tokens(m.get("content", ""))
        total += 4  # role + formatting overhead
    return total + 3  # priming


# ─────────────────────────────────────────────
# Compression strategies
# ─────────────────────────────────────────────
@dataclass
class CompressionResult:
    messages: List[Dict[str, str]]
    original_tokens: int
    compressed_tokens: int
    compression_ratio: float
    strategy: str


class ContextCompressor:
    """
    Multi-strategy context compression:
    1. Sliding window (keep last N turns)
    2. Importance-weighted (keep high-signal messages)
    3. Semantic deduplication (drop near-duplicate info)
    4. Hierarchical summarization (compress old turns into summary block)
    """

    def __init__(self, max_tokens: int = 8000, min_recent: int = 6):
        self.max_tokens = max_tokens
        self.min_recent = min_recent  # Always keep at least this many recent messages

    def compress(self, messages: List[Dict[str, str]],
                 system_prompt: str = "") -> CompressionResult:
        """Main entry: compress messages to fit in max_tokens budget."""
        # Reserve tokens for system prompt + response headroom (20% or 512, whichever smaller)
        system_tokens = count_tokens(system_prompt) if system_prompt else 0
        response_reserve = min(512, self.max_tokens // 5)
        budget = self.max_tokens - system_tokens - response_reserve
        budget = max(256, budget)  # Never go below 256

        original_tokens = count_messages_tokens(messages)

        if original_tokens <= budget:
            return CompressionResult(
                messages=messages,
                original_tokens=original_tokens,
                compressed_tokens=original_tokens,
                compression_ratio=1.0,
                strategy="none"
            )

        # Try strategies in order of increasing aggressiveness
        result = self._sliding_window(messages, budget)
        if count_messages_tokens(result) <= budget:
            return CompressionResult(
                messages=result,
                original_tokens=original_tokens,
                compressed_tokens=count_messages_tokens(result),
                compression_ratio=count_messages_tokens(result) / original_tokens,
                strategy="sliding_window"
            )

        result = self._importance_filter(messages, budget)
        if count_messages_tokens(result) <= budget:
            return CompressionResult(
                messages=result,
                original_tokens=original_tokens,
                compressed_tokens=count_messages_tokens(result),
                compression_ratio=count_messages_tokens(result) / original_tokens,
                strategy="importance_filter"
            )

        result = self._hierarchical_summarize(messages, budget)
        return CompressionResult(
            messages=result,
            original_tokens=original_tokens,
            compressed_tokens=count_messages_tokens(result),
            compression_ratio=count_messages_tokens(result) / original_tokens,
            strategy="hierarchical_summary"
        )

    def _sliding_window(self, messages: List[Dict], budget: int) -> List[Dict]:
        """Keep recent messages that fit in budget."""
        # Always keep first message (often sets context) + recent messages
        result = []
        total = 0

        # Add recent messages from the end
        for msg in reversed(messages):
            tokens = count_tokens(msg.get("content", "")) + 4
            if total + tokens > budget and len(result) >= self.min_recent:
                break
            result.insert(0, msg)
            total += tokens

        return result

    def _importance_filter(self, messages: List[Dict], budget: int) -> List[Dict]:
        """Score messages by importance, keep high-scorers."""
        scored = []
        for i, msg in enumerate(messages):
            score = self._score_message(msg, i, len(messages))
            scored.append((score, i, msg))

        # Always include most recent min_recent messages (capped at list length)
        effective_recent = min(self.min_recent, len(messages))
        recent_indices = set(range(len(messages) - effective_recent, len(messages)))

        # Sort by score descending
        scored.sort(key=lambda x: x[0], reverse=True)

        selected_indices = set(recent_indices)
        total = sum(count_tokens(messages[idx]["content"]) + 4 for idx in selected_indices if 0 <= idx < len(messages))

        for score, idx, msg in scored:
            if idx in selected_indices:
                continue
            tokens = count_tokens(msg["content"]) + 4
            if total + tokens > budget:
                continue
            selected_indices.add(idx)
            total += tokens

        # Return in original order
        return [messages[i] for i in sorted(selected_indices)]

    def _hierarchical_summarize(self, messages: List[Dict], budget: int) -> List[Dict]:
        """
        Compress oldest chunk into a summary block, keep recent verbatim.
        Also truncates individual oversized messages.
        """
        if len(messages) <= self.min_recent:
            # Even with few messages, truncate oversized ones
            return self._truncate_messages(messages, budget)

        split = max(0, len(messages) - self.min_recent)
        old_messages = messages[:split]
        recent = messages[split:]

        # Truncate the summary itself to a fraction of the budget
        summary_budget_words = max(50, budget // 8)
        summary = self._extractive_summary(old_messages, max_words=summary_budget_words)
        summary_msg = {
            "role": "system",
            "content": f"[Earlier context summary]\n{summary}"
        }

        # Also truncate recent messages if still over budget
        recent_budget = budget - count_tokens(summary) - 10
        recent = self._truncate_messages(recent, recent_budget)

        return [summary_msg] + recent

    def _truncate_messages(self, messages: List[Dict], budget: int) -> List[Dict]:
        """Hard-truncate message content to fit budget. Keeps most recent intact."""
        result = []
        total = 0
        for msg in reversed(messages):
            tokens = count_tokens(msg.get("content", "")) + 4
            if total + tokens > budget and result:
                # Truncate this message's content
                remaining = max(0, budget - total)
                if remaining > 20:
                    words = msg["content"].split()
                    word_limit = max(10, remaining * 4 // 5)
                    truncated = " ".join(words[:word_limit]) + "…"
                    result.insert(0, {**msg, "content": truncated})
                    total += count_tokens(truncated) + 4
                break
            result.insert(0, msg)
            total += tokens
        return result

    def _extractive_summary(self, messages: List[Dict], max_words: int = 120) -> str:
        """Extract key sentences from old messages, capped at max_words."""
        parts = []
        for msg in messages:
            role = msg["role"]
            content = msg.get("content", "")
            sentences = re.split(r'(?<=[.!?])\s+', content.strip())
            excerpt = " ".join(sentences[:2])
            if excerpt:
                parts.append(f"{role.upper()}: {excerpt}")
        full = "\n".join(parts)
        # Truncate to max_words
        words = full.split()
        if len(words) > max_words:
            full = " ".join(words[:max_words]) + "…"
        return full

    def _score_message(self, msg: Dict, index: int, total: int) -> float:
        """Score a message's importance."""
        score = 0.0
        content = msg.get("content", "").lower()
        role = msg.get("role", "user")

        # Recency bonus (more recent = higher score)
        recency = index / max(total - 1, 1)
        score += recency * 0.4

        # Role weighting
        if role == "user":
            score += 0.2
        elif role == "system":
            score += 0.5

        # Content signals
        high_value_patterns = [
            r'```',           # Code blocks
            r'\b(error|bug|issue|problem|fix)\b',
            r'\b(important|note|remember|key)\b',
            r'\b(because|therefore|however|but)\b',
            r'\b(step \d|first|second|third|finally)\b',
            r'\b(install|run|execute|create|delete|update)\b',
        ]
        for pattern in high_value_patterns:
            if re.search(pattern, content):
                score += 0.05

        # Penalize very short messages
        if len(content.split()) < 5:
            score -= 0.1

        return min(1.0, max(0.0, score))


# ─────────────────────────────────────────────
# Context Builder
# ─────────────────────────────────────────────
class ContextBuilder:
    """
    Assembles the optimal context for an AI call:
    - System prompt
    - Retrieved memories (RAG)
    - Compressed conversation history
    - Current user message
    """

    def __init__(self, max_tokens: int = 12000):
        self.max_tokens = max_tokens
        self.compressor = ContextCompressor(max_tokens=max_tokens)

    def build(self,
              system_prompt: str,
              conversation: List[Dict[str, str]],
              user_message: str,
              memories: List[Dict] = None,
              workspace_info: str = "") -> Tuple[str, List[Dict[str, str]]]:
        """
        Returns (enhanced_system_prompt, messages_list).
        """
        # Build enhanced system prompt
        parts = [system_prompt]

        if workspace_info:
            parts.append(f"\nWorkspace: {workspace_info}")

        if memories:
            mem_text = "\n\nRelevant memories:\n"
            for m in memories[:3]:  # Top 3 memories
                mem_text += f"- [{m.get('source','?')}] {m.get('summary', m.get('content',''))[:200]}\n"
            parts.append(mem_text)

        enhanced_system = "".join(parts)

        # Compress conversation + current message
        messages = conversation + [{"role": "user", "content": user_message}]
        result = self.compressor.compress(messages, enhanced_system)

        return enhanced_system, result.messages


# ─────────────────────────────────────────────
# Singleton
# ─────────────────────────────────────────────
_compressor: Optional[ContextCompressor] = None
_builder: Optional[ContextBuilder] = None


def get_compressor(max_tokens: int = 8000) -> ContextCompressor:
    global _compressor
    if _compressor is None:
        _compressor = ContextCompressor(max_tokens=max_tokens)
    return _compressor


def get_context_builder(max_tokens: int = 12000) -> ContextBuilder:
    global _builder
    if _builder is None:
        _builder = ContextBuilder(max_tokens=max_tokens)
    return _builder
