"""FastAPI app: REST routes + the MCP server mounted at /mcp.

Mount order matters: REST routes are registered first, then the MCP ASGI app
is mounted at "/" (it owns exactly the /mcp route). The MCP session manager
must run for the app's whole lifespan, even in stateless mode.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import engine
from app.mcp_server.auth import BearerAuthMiddleware
from app.mcp_server.server import mcp_asgi_app, mcp_server
from app.models import Base


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)  # idempotent; seed is a separate step
    async with mcp_server.session_manager.run():
        yield


app = FastAPI(title="OxiEats", version="0.1.0", lifespan=lifespan)
app.add_middleware(BearerAuthMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "OxiEats", "mcp": "/mcp"}


@app.get("/")
def root() -> dict:
    return {
        "service": "OxiEats + Omilo",
        "docs": "/docs",
        "health": "/health",
        "mcp_endpoint": "/mcp (Streamable HTTP, Bearer auth)",
    }


app.mount("/", mcp_asgi_app)
