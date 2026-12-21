"""Code-level chat safety: output secret redaction + rate limiting.

The model never receives secrets, so this filter is a second net, not the
only one. Rate limiting protects the LLM bill from spam/cost attacks.
"""

from __future__ import annotations

import re
import time
import uuid
from collections import defaultdict, deque

from app.errors import AppError

MAX_MESSAGE_CHARS = 1000
RATE_LIMIT_PER_MINUTE = 20

_SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_-]{16,}"),            # OpenAI-style keys
    re.compile(r"AIza[A-Za-z0-9_-]{20,}"),           # Google API keys
    re.compile(r"gsk_[A-Za-z0-9]{20,}"),             # Groq keys
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{16,}", re.IGNORECASE),
    re.compile(r"\b[A-Za-z0-9_-]{43}\b"),            # our opaque tokens
]


def redact_secrets(text: str) -> str:
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("[redacted]", text)
    return text


class RateLimiter:
    """In-memory sliding window. Enough for one Render instance; the
    honest trade-off is documented in ARCHITECTURE.md."""

    def __init__(self, per_minute: int = RATE_LIMIT_PER_MINUTE):
        self.per_minute = per_minute
        self._hits: dict[uuid.UUID, deque] = defaultdict(deque)

    def check(self, user_id: uuid.UUID) -> None:
        now = time.monotonic()
        hits = self._hits[user_id]
        while hits and hits[0] < now - 60:
            hits.popleft()
        if len(hits) >= self.per_minute:
            raise AppError(
                "RATE_LIMITED",
                "Too many messages in a minute. Give Omilo a short breather.",
                status=429,
            )
        hits.append(now)


chat_rate_limiter = RateLimiter()


def validate_message(message: str) -> str:
    message = (message or "").strip()
    if not message:
        raise AppError("EMPTY_MESSAGE", "Say something to Omilo first.", status=422)
    if len(message) > MAX_MESSAGE_CHARS:
        raise AppError(
            "MESSAGE_TOO_LONG",
            f"Keep messages under {MAX_MESSAGE_CHARS} characters.",
            status=422,
        )
    return message
