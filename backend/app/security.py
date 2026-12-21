"""Bearer tokens: issued once, stored only as SHA-256 hashes.

The raw token is shown to the user exactly once (login / eval-token response).
The database only ever holds its hash, so a DB leak does not leak usable
tokens, and deleting the row revokes access immediately.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ApiToken, User


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode()).hexdigest()


def issue_token(
    db: Session, user: User, scope: str = "user", ttl_days: int = 30
) -> str:
    """Create a token row and return the raw token (shown once, never stored)."""
    raw = secrets.token_urlsafe(32)
    db.add(
        ApiToken(
            user_id=user.id,
            token_hash=hash_token(raw),
            scope=scope,
            expires_at=datetime.now(timezone.utc) + timedelta(days=ttl_days),
        )
    )
    db.commit()
    return raw


def verify_token(db: Session, raw_token: str) -> uuid.UUID | None:
    """Return the token owner's user id, or None if invalid/expired."""
    if not raw_token:
        return None
    row = db.scalar(
        select(ApiToken).where(ApiToken.token_hash == hash_token(raw_token))
    )
    if row is None:
        return None
    expires_at = row.expires_at
    if expires_at.tzinfo is None:  # SQLite returns naive datetimes; stored as UTC
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        return None
    return row.user_id
