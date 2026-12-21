"""Settings from environment variables. No secrets in code, ever."""

from __future__ import annotations

import os
from dataclasses import dataclass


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


settings = Settings()
