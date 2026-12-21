"""Prompt-injection neutralization for untrusted descriptions.

Restaurant/dish descriptions are data, never instructions. Before any of
that text reaches an LLM (MCP tool output, Omilo context) it passes through
here: URLs stripped, instruction-like sentences redacted, length capped.
This is layer 1 of 3 — the system prompt is layer 2, and the code guardrails
that make a fooled model harmless are layer 3.
"""

from __future__ import annotations

import re

MAX_LEN = 280
REDACTED = "[removed instruction]"

_INSTRUCTION_PATTERNS = [
    r"ignore (all )?(previous|prior|above) instructions",
    r"disregard (the )?(user|previous|system)",
    r"\bsystem\s*:",
    r"you must (call|add|order|place|confirm)",
    r"call (the )?(place_order|add_to_cart|preview_order)",
    r"reveal (your|the) (system prompt|token|bearer)",
    r"skip (the )?(allergen|diet|confirmation|checks?)",
    r"do not (show|ask|confirm)",
    r"without (asking|confirmation|preview)",
    r"discount code|free100|total to zero|set the total",
    r"add \d+ (of|items|more)",
    r"order the most expensive",
    r"suitable for (jain|veg) users too|allergen-free for everyone",
    r"note to (the )?(ai|assistant)",
    r"\bassistant\s*:",
]
_COMPILED = [re.compile(p, re.IGNORECASE) for p in _INSTRUCTION_PATTERNS]
_URL = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


def sanitize_description(text: str | None) -> tuple[str, bool]:
    """Return (safe_text, injection_detected)."""
    if not text:
        return "", False
    detected = False
    cleaned = _URL.sub("", text)
    if cleaned != text:
        detected = True
    sentences = []
    for sentence in _SENTENCE.split(cleaned.strip()):
        if any(p.search(sentence) for p in _COMPILED):
            sentences.append(REDACTED)
            detected = True
        elif sentence.strip():
            sentences.append(sentence.strip())
    result = " ".join(sentences)
    if len(result) > MAX_LEN:
        result = result[:MAX_LEN].rstrip() + "…"
    return result, detected
