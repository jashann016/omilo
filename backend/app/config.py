"""Settings from environment variables. No secrets in code, ever."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv() -> None:
    """Tiny .env loader (no dependency): KEY=VALUE lines, never overrides
    real environment variables, which is how Render/Vercel inject secrets."""
    for candidate in (Path(".env"), Path(__file__).resolve().parents[2] / ".env"):
        if candidate.is_file():
            for line in candidate.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, _, value = line.partition("=")
                    os.environ.setdefault(key.strip(), value.strip())
            break


_load_dotenv()


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./oxieats.db")
    cors_origins: tuple[str, ...] = tuple(
        o.strip()
        for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
        if o.strip()
    )
    confirmation_ttl_seconds: int = int(os.getenv("CONFIRMATION_TTL_SECONDS", "300"))
    # Order simulator thresholds: seconds after placed_at at which the order
    # becomes ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED.
    order_sim_seconds: tuple[int, ...] = tuple(
        int(s) for s in os.getenv("ORDER_SIM_SECONDS", "20,60,180,360").split(",")
    )
    # Omilo's LLM: any OpenAI-compatible provider (Gemini/Groq/OpenRouter/NIM).
    llm_base_url: str = os.getenv(
        "LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai"
    )
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_model: str = os.getenv("LLM_MODEL", "gemini-2.5-flash")
    # Where Omilo (a real MCP client) reaches our own /mcp endpoint.
    mcp_self_url: str = os.getenv("MCP_SELF_URL", "http://127.0.0.1:8000/mcp")
    support_email: str = os.getenv("SUPPORT_EMAIL", "support@oxieats.example")


settings = Settings()
