"""Milo agent loop: LLM ⇄ MCP tools, with a code-level confirmation gate.

Events yielded for SSE: token, tool_call, tool_result, cart, order, done.
The gate: place_order is refused by THIS code if its confirmation_id was
previewed in the same user turn — the model cannot skip the user's "yes"
even if prompt-injected. Reconfirmed=true likewise needs a prior turn in
which the amount question was asked.
"""

from __future__ import annotations

import json
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.prompts import preference_summary, system_prompt
from app.agent.safety import redact_secrets
from app.models import ChatMessage, Order, User

MAX_TOOL_STEPS = 8
HISTORY_MESSAGES = 20
CART_TOOLS = {"add_to_cart", "view_cart"}
ORDER_TOOLS = {"place_order", "track_order", "cancel_order"}


def _history(db: Session, user: User) -> list[dict]:
    rows = list(db.scalars(
        select(ChatMessage)
        .where(ChatMessage.user_id == user.id)
        .order_by(ChatMessage.created_at.desc())
        .limit(HISTORY_MESSAGES)
    ))[::-1]
    messages = []
    for row in rows:
        if row.role in ("user", "assistant") and row.content:
            messages.append({"role": row.role, "content": row.content})
        elif row.role == "tool" and row.tool_name:
            messages.append({
                "role": "assistant",
                "content": f"[tool {row.tool_name} result: {row.tool_result_summary}]",
            })
    return messages


def _save(db: Session, user: User, role: str, content: str | None = None,
          tool_name: str | None = None, tool_args: dict | None = None,
          tool_result: dict | None = None, prompt_tokens=None,
          completion_tokens=None, latency_ms=None) -> None:
    db.add(ChatMessage(
        user_id=user.id, role=role, content=content, tool_name=tool_name,
        tool_args=tool_args,
        tool_result_summary=(
            json.dumps(tool_result)[:4000] if tool_result is not None else None
        ),
        llm_tokens=(
            (prompt_tokens or 0) + (completion_tokens or 0)
            if prompt_tokens is not None or completion_tokens is not None
            else None
        ),
        latency_ms=latency_ms,
    ))
    db.commit()


async def run_chat(db: Session, user: User, message: str, llm, executor):
    """Async generator of SSE-ready event dicts for one user message."""
    started = time.monotonic()
    orders = list(db.scalars(
        select(Order).where(Order.user_id == user.id)
        .order_by(Order.placed_at.desc()).limit(5)
    ))
    messages = [
        {"role": "system",
         "content": system_prompt(user, preference_summary(orders))},
        *_history(db, user),
        {"role": "user", "content": message},
    ]
    # What earlier turns already established (for the confirmation gate).
    prior_tool_results = [
        m["content"] for m in messages if m["content"].startswith("[tool ")
    ]
    reconfirm_asked_before = any(
        "RECONFIRMATION_REQUIRED" in text for text in prior_tool_results
    )
    _save(db, user, "user", content=message)

    tools = await executor.list_tools_openai_format()
    previewed_this_turn: set[str] = set()
    tool_calls_made = 0
    final_text = ""

    for _step in range(MAX_TOOL_STEPS + 1):
        response = None
        held = ""  # sentence buffer: redact before emit, secrets can't split out
        async for kind, payload in llm.chat_stream(messages, tools):
            if kind == "token":
                held += payload
                cut = max(held.rfind(". "), held.rfind("! "),
                          held.rfind("? "), held.rfind("\n"))
                if cut >= 0:
                    emit, held = held[: cut + 1], held[cut + 1:]
                    yield {"type": "token", "text": redact_secrets(emit)}
            else:
                response = payload
        if held:
            yield {"type": "token", "text": redact_secrets(held)}
        if response is None:
            break
        final_text = redact_secrets(response.content or "")
        if not response.tool_calls:
            _save(db, user, "assistant", content=final_text,
                  prompt_tokens=response.prompt_tokens,
                  completion_tokens=response.completion_tokens,
                  latency_ms=int((time.monotonic() - started) * 1000))
            break

        messages.append({
            "role": "assistant",
            "content": response.content or None,
            "tool_calls": [
                {"id": c.id, "type": "function",
                 "function": {"name": c.name,
                              "arguments": json.dumps(c.arguments)},
                 # Echo Gemini's thought signature back exactly as sent,
                 # or the provider rejects the follow-up request.
                 **({"extra_content": c.extra_content}
                    if getattr(c, "extra_content", None) else {})}
                for c in response.tool_calls
            ],
        })
        for call in response.tool_calls:
            tool_calls_made += 1
            yield {"type": "tool_call", "name": call.name,
                   "arguments": call.arguments}

            # --- confirmation gate, in code, before the tool runs ---
            blocked = None
            if call.name == "place_order":
                cid = str(call.arguments.get("confirmation_id", ""))
                if cid in previewed_this_turn:
                    blocked = {
                        "error": {
                            "code": "CONFIRMATION_NEEDS_USER_YES",
                            "message": "Show the preview and wait for the "
                                       "user's yes in their next message "
                                       "before placing the order.",
                            "details": {},
                        }
                    }
                elif call.arguments.get("reconfirmed") and not reconfirm_asked_before:
                    blocked = {
                        "error": {
                            "code": "RECONFIRMATION_NEEDS_USER_YES",
                            "message": "Ask the user to confirm the amount "
                                       "first; reconfirmed=true is only for "
                                       "the retry after they agree.",
                            "details": {},
                        }
                    }
            if blocked is not None:
                result, is_error = blocked, True
            else:
                result, is_error = await executor.call(call.name, call.arguments)

            if call.name == "preview_order" and not is_error:
                previewed_this_turn.add(str(result.get("confirmation_id", "")))
            _save(db, user, "tool", tool_name=call.name,
                  tool_args=call.arguments, tool_result=result)
            yield {"type": "tool_result", "name": call.name,
                   "is_error": is_error, "result": result}
            if call.name in CART_TOOLS and not is_error:
                yield {"type": "cart", "cart": result}
            if call.name in ORDER_TOOLS and not is_error:
                yield {"type": "order", "order": result}
            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": json.dumps(result),
            })
    else:
        final_text = ("I got tangled up there. Your cart is saved — "
                      "tell me how you'd like to continue.")
        yield {"type": "token", "text": final_text}
        _save(db, user, "assistant", content=final_text)

    yield {
        "type": "done",
        "tool_calls": tool_calls_made,
        "latency_ms": int((time.monotonic() - started) * 1000),
    }
