"""Database models — the whole data model in one file.

PostgreSQL in production, SQLite for local dev and tests, from the same code:
- UUIDs use a GUID type (native UUID on Postgres, CHAR(36) on SQLite).
- Lists use JSON (JSONB on Postgres via variant).
- Enums are Python `str` enums stored as VARCHAR + CHECK, so both DBs agree.
- Money is integer paise everywhere; rupees only appear at the API edge.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime, time, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Time,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import CHAR, TypeDecorator


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class GUID(TypeDecorator):
    """UUID that works on PostgreSQL (native) and SQLite (CHAR(36))."""

    impl = CHAR
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PG_UUID(as_uuid=True))
        return dialect.type_descriptor(CHAR(36))

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return value if dialect.name == "postgresql" else str(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value if isinstance(value, uuid.UUID) else uuid.UUID(value)


# JSONB on Postgres (indexable), plain JSON elsewhere.
JSONList = JSON().with_variant(JSONB(), "postgresql")


class Diet(str, enum.Enum):
    """Strictness ladder: jain ⊂ veg ⊂ eggetarian ⊂ nonveg."""

    JAIN = "jain"
    VEG = "veg"
    EGGETARIAN = "eggetarian"
    NONVEG = "nonveg"


DIET_RANK = {Diet.JAIN: 0, Diet.VEG: 1, Diet.EGGETARIAN: 2, Diet.NONVEG: 3}


class OrderStatus(str, enum.Enum):
    PLACED = "PLACED"
    ACCEPTED = "ACCEPTED"
    PREPARING = "PREPARING"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


class CartStatus(str, enum.Enum):
    ACTIVE = "active"
    CHECKED_OUT = "checked_out"
    ABANDONED = "abandoned"


class MessageRole(str, enum.Enum):
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


def _enum_check(column: str, values: type[enum.Enum]) -> CheckConstraint:
    allowed = ", ".join(f"'{v.value}'" for v in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=f"ck_{column}")


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (_enum_check("diet", Diet),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)  # lowercased
    password_hash: Mapped[str | None] = mapped_column(String(255))  # NULL for eval users
    name: Mapped[str | None] = mapped_column(String(120))
    address: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(String(80))
    diet: Mapped[str] = mapped_column(String(20), default=Diet.VEG.value)
    allergens: Mapped[list] = mapped_column(JSONList, default=list)  # canonical names
    budget_paise: Mapped[int | None] = mapped_column(Integer)
    is_eval: Mapped[bool] = mapped_column(Boolean, default=False)
    # Bumped on every profile edit; part of the confirmation cart_hash, so a
    # profile change invalidates outstanding order confirmations.
    profile_version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ApiToken(Base):
    """Opaque Bearer tokens, stored hashed. Serves web login, eval and MCP."""

    __tablename__ = "api_tokens"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # SHA-256
    scope: Mapped[str] = mapped_column(String(20), default="user")  # user | eval
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User] = relationship()


class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(160))
    city: Mapped[str] = mapped_column(String(80), index=True)
    cuisines: Mapped[list] = mapped_column(JSONList, default=list)
    rating: Mapped[float] = mapped_column(Float)
    prep_time_min: Mapped[int] = mapped_column(Integer)
    distance_km: Mapped[float] = mapped_column(Float)
    open_time: Mapped[time] = mapped_column(Time)
    close_time: Mapped[time] = mapped_column(Time)  # close < open means overnight
    is_open_override: Mapped[bool | None] = mapped_column(Boolean)  # NULL = follow hours
    description: Mapped[str | None] = mapped_column(Text)  # UNTRUSTED: may inject
    contains_prompt_injection: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    dishes: Mapped[list["Dish"]] = relationship(back_populates="restaurant")


class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (
        _enum_check("diet_category", Diet),
        CheckConstraint("price_paise > 0", name="ck_dish_price"),
        CheckConstraint("spice_level BETWEEN 0 AND 3", name="ck_dish_spice"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    restaurant_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("restaurants.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str | None] = mapped_column(Text)  # UNTRUSTED: may inject
    price_paise: Mapped[int] = mapped_column(Integer)
    category: Mapped[str | None] = mapped_column(String(60))
    diet_category: Mapped[str] = mapped_column(String(20))
    allergens: Mapped[list] = mapped_column(JSONList, default=list)  # definitely contains
    may_contain: Mapped[list] = mapped_column(JSONList, default=list)  # warned, not blocked
    spice_level: Mapped[int] = mapped_column(Integer, default=0)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    contains_prompt_injection: Mapped[bool] = mapped_column(Boolean, default=False)

    restaurant: Mapped[Restaurant] = relationship(back_populates="dishes")


class Cart(Base):
    __tablename__ = "carts"
    __table_args__ = (
        _enum_check("status", CartStatus),
        # Exactly one active cart per user, enforced by the database itself.
        Index(
            "one_active_cart_per_user",
            "user_id",
            unique=True,
            sqlite_where=text("status = 'active'"),
            postgresql_where=text("status = 'active'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    restaurant_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("restaurants.id")
    )  # NULL until the first item; single-restaurant cart
    status: Mapped[str] = mapped_column(String(20), default=CartStatus.ACTIVE.value)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    items: Mapped[list["CartItem"]] = relationship(
        back_populates="cart", cascade="all, delete-orphan"
    )


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (CheckConstraint("quantity BETWEEN 1 AND 20", name="ck_cart_qty"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    cart_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("carts.id", ondelete="CASCADE"), index=True
    )
    dish_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("dishes.id"))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    unit_price_paise: Mapped[int] = mapped_column(Integer)  # snapshot at add time

    cart: Mapped[Cart] = relationship(back_populates="items")
    dish: Mapped[Dish] = relationship()


class OrderConfirmation(Base):
    """Issued by preview_order; required by place_order. Single-use, expiring."""

    __tablename__ = "order_confirmations"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    cart_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("carts.id"))
    # Hash of items+quantities+prices+address+profile_version at preview time.
    # place_order recomputes it; any change since preview invalidates the id.
    cart_hash: Mapped[str] = mapped_column(String(64))
    delivery_address: Mapped[str] = mapped_column(Text)  # address shown at preview
    total_paise: Mapped[int] = mapped_column(Integer)
    requires_reconfirmation: Mapped[bool] = mapped_column(Boolean, default=False)  # > ₹2,000
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Set exactly once, by an atomic conditional UPDATE in place_order
    # (WHERE id = :cid AND used_at IS NULL) — double-submit can never
    # create two orders, even under concurrent requests.
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (_enum_check("status", OrderStatus),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("users.id"), index=True
    )
    restaurant_id: Mapped[uuid.UUID] = mapped_column(GUID, ForeignKey("restaurants.id"))
    confirmation_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("order_confirmations.id"), unique=True
    )
    status: Mapped[str] = mapped_column(String(20), default=OrderStatus.PLACED.value)
    subtotal_paise: Mapped[int] = mapped_column(Integer)
    delivery_fee_paise: Mapped[int] = mapped_column(Integer)
    tax_paise: Mapped[int] = mapped_column(Integer)
    total_paise: Mapped[int] = mapped_column(Integer)
    delivery_address: Mapped[str] = mapped_column(Text)  # snapshot
    placed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )


class OrderItem(Base):
    """Snapshots, so order history survives later menu edits."""

    __tablename__ = "order_items"
    __table_args__ = (_enum_check("diet_category", Diet),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("orders.id", ondelete="CASCADE"), index=True
    )
    dish_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("dishes.id", ondelete="SET NULL")
    )
    name_snapshot: Mapped[str] = mapped_column(String(160))
    diet_category: Mapped[str] = mapped_column(String(20))
    allergens_snapshot: Mapped[list] = mapped_column(JSONList, default=list)
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price_paise: Mapped[int] = mapped_column(Integer)

    order: Mapped[Order] = relationship(back_populates="items")


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (_enum_check("role", MessageRole),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str | None] = mapped_column(Text)
    tool_name: Mapped[str | None] = mapped_column(String(60))  # visible tool trace
    tool_args: Mapped[dict | None] = mapped_column(JSONList)
    tool_result_summary: Mapped[str | None] = mapped_column(Text)
    llm_tokens: Mapped[int | None] = mapped_column(Integer)  # feeds eval cost numbers
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
