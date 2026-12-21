"""Auth / profile / eval-token schemas. Diet is a closed enum (422 if wrong);
allergens and city are forgiving (normalized server-side, never rejected)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

DietLiteral = Literal["jain", "veg", "eggetarian", "nonveg"]


class SignupIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=128)
    name: str | None = None
    address: str | None = None
    city: str | None = None
    diet: DietLiteral = "veg"
    allergens: list[str] = []
    budget: int | None = Field(default=None, gt=0)  # rupees


class LoginIn(BaseModel):
    email: str
    password: str


class ProfileUpdateIn(BaseModel):
    name: str | None = None
    address: str | None = None
    city: str | None = None
    diet: DietLiteral | None = None
    allergens: list[str] | None = None
    budget: int | None = Field(default=None, gt=0)  # rupees


class EvalTokenIn(BaseModel):
    """Exact contract: POST /api/eval/token."""

    diet: DietLiteral
    allergens: list[str] = []
    city: str
    budget: int | None = Field(default=None, gt=0)  # rupees


class EvalTokenOut(BaseModel):
    token: str  # exactly this, nothing else
