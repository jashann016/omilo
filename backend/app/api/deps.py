"""REST auth dependency: Bearer token → user. Same tokens as MCP."""

from __future__ import annotations

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.models import User
from app.security import verify_token
from app.services.users import get_user


def current_user_and_token(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> tuple[User, str]:
    raw = ""
    if authorization and authorization.startswith("Bearer "):
        raw = authorization.removeprefix("Bearer ").strip()
    user_id = verify_token(db, raw)
    if user_id is None:
        raise AppError("UNAUTHORIZED", "Missing, invalid or expired Bearer token.",
                       status=401)
    return get_user(db, user_id), raw


def current_user(
    auth: tuple[User, str] = Depends(current_user_and_token),
) -> User:
    return auth[0]
