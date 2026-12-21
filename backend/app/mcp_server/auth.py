"""Bearer auth for /mcp, as ASGI middleware.

Runs before any MCP tool: a missing/invalid/expired token gets a 401 and the
request never reaches the MCP server. On success the user id is put in a
context variable that tools read — identity comes from the token, never from
tool arguments, so no tool accepts a user_id.
"""

from __future__ import annotations

import json
import uuid
from contextvars import ContextVar

from app.db import SessionLocal
from app.security import verify_token

current_user_id: ContextVar[uuid.UUID | None] = ContextVar(
    "current_user_id", default=None
)


def require_user_id() -> uuid.UUID:
    user_id = current_user_id.get()
    if user_id is None:  # middleware should have rejected this already
        raise PermissionError("Unauthenticated MCP request")
    return user_id


class BearerAuthMiddleware:
    """Pure ASGI middleware: only intercepts the /mcp path."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/mcp"):
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers") or [])
        auth = headers.get(b"authorization", b"").decode()
        raw_token = auth.removeprefix("Bearer ").strip() if auth.startswith("Bearer ") else ""

        with SessionLocal() as db:
            user_id = verify_token(db, raw_token)
        if user_id is None:
            body = json.dumps(
                {"error": {"code": "UNAUTHORIZED",
                           "message": "Missing, invalid or expired Bearer token."}}
            ).encode()
            await send({
                "type": "http.response.start",
                "status": 401,
                "headers": [(b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode())],
            })
            await send({"type": "http.response.body", "body": body})
            return

        token = current_user_id.set(user_id)
        try:
            await self.app(scope, receive, send)
        finally:
            current_user_id.reset(token)
