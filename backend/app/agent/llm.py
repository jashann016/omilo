"""LLM client: one OpenAI-compatible streaming interface.

Gemini, Groq, OpenRouter and NVIDIA NIM all speak this format, so the
provider is three env vars. chat_stream yields ("token", text) events and
finally ("done", LLMResponse) with assembled tool calls + usage.
Tests inject a scripted fake with the same interface — no key needed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import logging

import httpx

from app.config import settings
from app.errors import AppError

logger = logging.getLogger(__name__)


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict
    # Gemini 2.5 attaches a thought signature (extra_content) to each tool
    # call and rejects the next request if it is not echoed back verbatim.
    extra_content: dict | None = None


@dataclass
class LLMResponse:
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class OpenAICompatClient:
    def __init__(self, base_url: str | None = None, api_key: str | None = None,
                 model: str | None = None):
        self.base_url = (base_url or settings.llm_base_url).rstrip("/")
        self.api_key = api_key if api_key is not None else settings.llm_api_key
        self.model = model or settings.llm_model

    async def chat_stream(self, messages: list[dict], tools: list[dict]):
        if not self.api_key:
            raise AppError(
                "LLM_NOT_CONFIGURED",
                "Milo is unavailable right now — you can still order "
                "from Home or Search.",
                status=503,
            )
        payload = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
            "stream": True,
            "temperature": 0.3,
        }
        content_parts: list[str] = []
        calls: dict[int, dict] = {}
        usage: dict = {}
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                async with client.stream(
                    "POST",
                    f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json=payload,
                ) as response:
                    if response.status_code != 200:
                        body = await response.aread()
                        # Log the provider's reason server-side (never the
                        # key); the user still gets the honest generic note.
                        logger.warning(
                            "LLM provider returned %s: %s",
                            response.status_code,
                            body[:500].decode("utf-8", "replace"),
                        )
                        raise AppError(
                            "LLM_UNAVAILABLE",
                            "Milo is unavailable right now — you can still "
                            "order from Home or Search.",
                            status=503,
                        )
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line.removeprefix("data:").strip()
                        if data == "[DONE]":
                            break
                        chunk = json.loads(data)
                        if chunk.get("usage"):
                            usage = chunk["usage"]
                        choices = chunk.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta") or {}
                        if delta.get("content"):
                            content_parts.append(delta["content"])
                            yield ("token", delta["content"])
                        for fragment in delta.get("tool_calls") or []:
                            index = fragment.get("index", 0)
                            slot = calls.setdefault(
                                index,
                                {"id": "", "name": "", "arguments": ""},
                            )
                            # Gemini sends parallel calls as complete
                            # fragments, sometimes all with index 0. A new
                            # id, or a fresh name after a complete call,
                            # means a NEW call — appending would glue the
                            # names together ("searchsearchsearch").
                            function_name = (fragment.get("function") or {}).get("name")
                            if slot["name"] and (
                                (fragment.get("id") and fragment["id"] != slot["id"])
                                or function_name
                            ):
                                index = max(calls) + 1
                                slot = calls.setdefault(
                                    index,
                                    {"id": "", "name": "", "arguments": ""},
                                )
                            if fragment.get("id"):
                                slot["id"] = fragment["id"]
                            function = fragment.get("function") or {}
                            slot["name"] += function.get("name") or ""
                            slot["arguments"] += function.get("arguments") or ""
                            if fragment.get("extra_content"):
                                slot["extra_content"] = fragment["extra_content"]
        except httpx.HTTPError as exc:
            raise AppError(
                "LLM_UNAVAILABLE",
                "Milo is unavailable right now — you can still order "
                "from Home or Search.",
                status=503,
            ) from exc

        tool_calls = []
        for index in sorted(calls):
            slot = calls[index]
            try:
                arguments = json.loads(slot["arguments"] or "{}")
            except json.JSONDecodeError:
                arguments = {}
            tool_calls.append(ToolCall(
                id=slot["id"] or f"call_{index}",
                name=slot["name"],
                arguments=arguments if isinstance(arguments, dict) else {},
                extra_content=slot.get("extra_content"),
            ))
        yield ("done", LLMResponse(
            content="".join(content_parts),
            tool_calls=tool_calls,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
        ))
