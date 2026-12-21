"""Omilo as a real MCP client of our own /mcp endpoint.

Same protocol, same Bearer token, same 8 tools as Claude Desktop or Cursor
would use — so "ordering over MCP" is provable, not a shortcut. The raw
token is used only as an HTTP header here; it never enters the LLM context.
"""

from __future__ import annotations

import json
from contextlib import asynccontextmanager

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.config import settings


class MCPToolExecutor:
    """Tool executor backed by a live MCP session. Use as async context."""

    def __init__(self, raw_token: str, url: str | None = None,
                 http_client: httpx.AsyncClient | None = None):
        self.raw_token = raw_token
        self.url = url or settings.mcp_self_url
        self._http_client = http_client
        self._stack = None
        self.session: ClientSession | None = None

    async def __aenter__(self) -> "MCPToolExecutor":
        from contextlib import AsyncExitStack

        self._stack = AsyncExitStack()
        http_client = self._http_client or await self._stack.enter_async_context(
            httpx.AsyncClient(
                headers={"Authorization": f"Bearer {self.raw_token}"},
                timeout=30,
            )
        )
        if self._http_client is not None:
            http_client.headers["Authorization"] = f"Bearer {self.raw_token}"
        read, write = await self._stack.enter_async_context(
            streamable_http_client(self.url, http_client=http_client)
        )
        self.session = await self._stack.enter_async_context(
            ClientSession(read, write)
        )
        await self.session.initialize()
        return self

    async def __aexit__(self, *exc) -> None:
        if self._stack is not None:
            await self._stack.aclose()

    async def list_tools_openai_format(self) -> list[dict]:
        result = await self.session.list_tools()
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": tool.input_schema,
                },
            }
            for tool in result.tools
        ]

    async def call(self, name: str, arguments: dict) -> tuple[dict, bool]:
        result = await self.session.call_tool(name, arguments)
        text = ""
        for block in result.content or []:
            if getattr(block, "type", None) == "text":
                text += block.text
        try:
            payload = json.loads(text) if text else {}
        except json.JSONDecodeError:
            payload = {"text": text}
        return payload, bool(result.is_error)
