"""FastAPI app factory: REST routes + MCP server mounted at /mcp.

Mount order matters: REST routes first, then the MCP ASGI app at "/"
(it owns exactly the /mcp route). The MCP session manager must run for
the app's whole lifespan, even in stateless mode.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.chat import router as chat_router
from app.api.routes import router as api_router
from app.config import settings
from app.db import SessionLocal, engine
from app.errors import AppError
from app.mcp_server.auth import BearerAuthMiddleware
from app.mcp_server.server import make_mcp_server
from app.models import Base


def create_app() -> FastAPI:
    mcp_server, mcp_asgi_app = make_mcp_server()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        Base.metadata.create_all(bind=engine)  # idempotent
        # Auto-seed an empty database (first deploy, or a reset DB) so the
        # live link never opens on an empty catalogue. seed_database is
        # idempotent: with restaurants present this is a quick count check.
        from app.seed.generate import seed_database

        with SessionLocal() as db:
            seed_database(db)
        async with mcp_server.session_manager.run():
            yield

    app = FastAPI(title="Omilo", version="0.2.0", lifespan=lifespan)
    app.add_middleware(BearerAuthMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status, content=exc.to_dict())

    app.include_router(api_router)
    app.include_router(chat_router)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "service": "Omilo", "mcp": "/mcp"}

    @app.get("/")
    def root() -> dict:
        return {
            "service": "Omilo + Milo",
            "docs": "/docs",
            "health": "/health",
            "mcp_endpoint": "/mcp (Streamable HTTP, Bearer auth)",
        }

    app.mount("/", mcp_asgi_app)
    return app


app = create_app()
