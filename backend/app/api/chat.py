"""Omilo chat API: SSE stream + history.

POST /api/chat/stream  {message} → text/event-stream of typed events:
token · tool_call · tool_result · cart · order · done · error
GET  /api/chat/history → recent user/assistant messages for the UI.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.llm import OpenAICompatClient
from app.agent.loop import run_chat
from app.agent.mcp_client import MCPToolExecutor
from app.agent.safety import chat_rate_limiter, validate_message
from app.api.deps import current_user, current_user_and_token
from app.db import SessionLocal, get_db
from app.errors import AppError
from app.models import ChatMessage, User

router = APIRouter(prefix="/api/chat")


class ChatIn(BaseModel):
    message: str


def get_llm() -> OpenAICompatClient:
    return OpenAICompatClient()


@router.post("/stream")
async def chat_stream(
    data: ChatIn,
    auth: tuple[User, str] = Depends(current_user_and_token),
    llm: OpenAICompatClient = Depends(get_llm),
):
    user, raw_token = auth
    message = validate_message(data.message)
    chat_rate_limiter.check(user.id)

    async def events():
        try:
            async with MCPToolExecutor(raw_token) as executor:
                with SessionLocal() as db:
                    db_user = db.get(User, user.id)
                    async for event in run_chat(db, db_user, message, llm, executor):
                        yield f"data: {json.dumps(event)}\n\n"
        except AppError as exc:
            yield f"data: {json.dumps({'type': 'error', **exc.to_dict()})}\n\n"
        except Exception:
            yield ("data: " + json.dumps({
                "type": "error",
                "error": {"code": "OMILO_UNAVAILABLE",
                          "message": "Omilo hit a snag. Your cart is saved; "
                                     "try again, or order manually.",
                          "details": {}},
            }) + "\n\n")

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/history")
def chat_history(user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    rows = list(db.scalars(
        select(ChatMessage)
        .where(ChatMessage.user_id == user.id,
               ChatMessage.role.in_(["user", "assistant"]))
        .order_by(ChatMessage.created_at.desc())
        .limit(50)
    ))[::-1]
    return {"messages": [
        {"role": r.role, "content": r.content,
         "at": r.created_at.isoformat() if r.created_at else None}
        for r in rows if r.content
    ]}
