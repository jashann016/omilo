"""Input schemas for the commerce operations — shared by REST and MCP tools,
so both doors validate identically. Defaults let an LLM/judge call minimally."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field


class SearchRestaurantsIn(BaseModel):
    query: str | None = None
    city: str | None = None  # default: profile city
    cuisine: str | None = None
    veg_only: bool = False
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_price_inr: int | None = Field(default=None, gt=0)
    max_eta_min: int | None = Field(default=None, gt=0)
    open_only: bool = False
    sort: Literal["relevance", "rating", "eta", "price"] = "relevance"
    limit: int = Field(default=10, ge=1, le=50)
    offset: int = Field(default=0, ge=0)


class GetMenuIn(BaseModel):
    restaurant_id: uuid.UUID
    query: str | None = None
    category: str | None = None
    include_incompatible: bool = False
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class AddToCartIn(BaseModel):
    dish_id: uuid.UUID
    quantity: int = Field(default=1, ge=0, le=20)
    # add: increment · set: absolute ("make it two", 0 removes) · remove: drop line
    mode: Literal["add", "set", "remove"] = "add"


class PreviewOrderIn(BaseModel):
    delivery_address: str | None = None  # default: profile address


class PlaceOrderIn(BaseModel):
    confirmation_id: uuid.UUID
    reconfirmed: bool = False  # must be True when total > ₹2,000


class TrackOrderIn(BaseModel):
    order_id: uuid.UUID | None = None  # omitted = latest active order


class CancelOrderIn(BaseModel):
    order_id: uuid.UUID
    reason: str | None = None
