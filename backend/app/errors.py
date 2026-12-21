"""One error type for the whole backend.

Services raise AppError; REST turns it into {error: {code, message, details}}
with the HTTP status, MCP turns it into a tool error with the same JSON.
Codes are stable strings an agent can branch on; messages say what to do next.
"""

from __future__ import annotations


class AppError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status: int = 400,
        details: dict | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = details or {}

    def to_dict(self) -> dict:
        return {"error": {"code": self.code, "message": self.message,
                          "details": self.details}}


def not_found(what: str = "Resource") -> AppError:
    # Another user's id also returns NOT_FOUND: never leak that it exists.
    return AppError("NOT_FOUND", f"{what} not found.", status=404)
