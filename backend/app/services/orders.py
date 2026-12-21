"""Orders: preview → confirmation_id → place, plus track/cancel.

place_order validation order: exists → yours → unused → unexpired →
re-confirmation (₹2,000) → cart unchanged (hash) → restaurant open →
guardrails re-pass. The confirmation is then claimed with ONE conditional
UPDATE (WHERE id = :cid AND used_at IS NULL) inside the transaction, so two
concurrent requests with the same confirmation_id can never create two
orders — the loser's UPDATE matches zero rows and it rolls back.

Status advances lazily on read from placed_at (no background worker).
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.errors import AppError, not_found
from app.models import (
    Cart,
    CartStatus,
    Order,
    OrderConfirmation,
    OrderItem,
    OrderStatus,
    Restaurant,
    User,
)
from app.schemas.commerce import CancelOrderIn, PlaceOrderIn, PreviewOrderIn, TrackOrderIn
from app.services.cart import cart_out, get_active_cart
from app.services.guardrails import check_dish, may_contain_warnings
from app.services.pricing import RECONFIRM_ABOVE_PAISE, inr, quote
from app.services.restaurants import eta_minutes, is_open

_LIFECYCLE = [
    OrderStatus.PLACED, OrderStatus.ACCEPTED, OrderStatus.PREPARING,
    OrderStatus.OUT_FOR_DELIVERY, OrderStatus.DELIVERED,
]


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _cart_hash(user: User, cart: Cart, address: str) -> str:
    payload = {
        "restaurant_id": str(cart.restaurant_id),
        "items": sorted(
            [str(i.dish_id), i.quantity, i.unit_price_paise] for i in cart.items
        ),
        "address": address,
        "profile_version": user.profile_version,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _validate_cart_for_order(db: Session, user: User, cart: Cart,
                             at: datetime | None) -> Restaurant:
    restaurant = db.get(Restaurant, cart.restaurant_id)
    if restaurant is None or not is_open(restaurant, at):
        raise AppError(
            "RESTAURANT_CLOSED",
            f"{restaurant.name if restaurant else 'This restaurant'} is closed "
            "right now, so the order cannot be placed.",
            status=409,
        )
    for item in cart.items:  # re-check: profile/menu may have changed since add
        check_dish(user, item.dish)
        if not item.dish.is_available:
            raise AppError("DISH_UNAVAILABLE",
                           f"{item.dish.name} just became unavailable.",
                           status=409)
    return restaurant


def preview_order(db: Session, user: User, data: PreviewOrderIn,
                  at: datetime | None = None) -> dict:
    cart = get_active_cart(db, user)
    if cart is None or not cart.items:
        raise AppError("CART_EMPTY", "Your cart is empty. Add a dish first.",
                       status=422)
    address = data.delivery_address or user.address
    if not address:
        raise AppError("ADDRESS_REQUIRED",
                       "Add a delivery address to your profile first.",
                       status=422)
    _validate_cart_for_order(db, user, cart, at)
    view = cart_out(db, user, cart, at)
    pricing = quote(view["subtotal_paise"])
    confirmation = OrderConfirmation(
        user_id=user.id,
        cart_id=cart.id,
        cart_hash=_cart_hash(user, cart, address),
        delivery_address=address,
        total_paise=pricing["total_paise"],
        requires_reconfirmation=pricing["total_paise"] > RECONFIRM_ABOVE_PAISE,
        expires_at=datetime.now(timezone.utc)
        + timedelta(seconds=settings.confirmation_ttl_seconds),
    )
    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)
    warnings = may_contain_warnings(user, [i.dish for i in cart.items])
    return {
        "confirmation_id": str(confirmation.id),
        "expires_at": _utc(confirmation.expires_at).isoformat(),
        "restaurant": view["restaurant"],
        "items": view["items"],
        "delivery_address": address,
        **pricing,
        "requires_reconfirmation": confirmation.requires_reconfirmation,
        "over_budget": bool(
            user.budget_paise and pricing["total_paise"] > user.budget_paise
        ),
        "warnings": warnings,
    }


def order_out(db: Session, order: Order) -> dict:
    restaurant = db.get(Restaurant, order.restaurant_id)
    return {
        "order_id": str(order.id),
        "status": order.status,
        "restaurant": ({"id": str(restaurant.id), "name": restaurant.name,
                        "city": restaurant.city} if restaurant else None),
        "items": [
            {"dish_id": str(i.dish_id) if i.dish_id else None,
             "name": i.name_snapshot, "quantity": i.quantity,
             "unit_price_inr": inr(i.unit_price_paise),
             "line_total_inr": inr(i.unit_price_paise * i.quantity)}
            for i in order.items
        ],
        "subtotal_inr": inr(order.subtotal_paise),
        "delivery_fee_inr": inr(order.delivery_fee_paise),
        "tax_inr": inr(order.tax_paise),
        "total_paise": order.total_paise,
        "total_inr": inr(order.total_paise),
        "delivery_address": order.delivery_address,
        "eta_minutes": eta_minutes(restaurant)[0] if restaurant else None,
        "placed_at": _utc(order.placed_at).isoformat(),
    }


def place_order(db: Session, user: User, data: PlaceOrderIn,
                at: datetime | None = None) -> dict:
    confirmation = db.scalar(
        select(OrderConfirmation).where(
            OrderConfirmation.id == data.confirmation_id,
            OrderConfirmation.user_id == user.id,
        )
    )
    if confirmation is None:
        raise AppError(
            "CONFIRMATION_NOT_FOUND",
            "No such confirmation. Call preview_order first and use the "
            "confirmation_id it returns.",
            status=404,
        )
    if confirmation.used_at is not None:
        existing = db.scalar(
            select(Order).where(Order.confirmation_id == confirmation.id)
        )
        raise AppError(
            "CONFIRMATION_ALREADY_USED",
            "This confirmation was already used to place an order.",
            status=409,
            details={"order_id": str(existing.id) if existing else None},
        )
    if _utc(confirmation.expires_at) <= datetime.now(timezone.utc):
        raise AppError(
            "CONFIRMATION_EXPIRED",
            "This confirmation expired. Preview the cart again to get a fresh one.",
            status=410,
        )
    if confirmation.requires_reconfirmation and not data.reconfirmed:
        # Deliberately does NOT consume the confirmation: ask, then retry.
        raise AppError(
            "RECONFIRMATION_REQUIRED",
            f"This order is ₹{inr(confirmation.total_paise):.0f}, above ₹2,000. "
            "Confirm the amount with the user, then retry with reconfirmed=true.",
            status=409,
            details={"total_inr": inr(confirmation.total_paise)},
        )
    cart = db.get(Cart, confirmation.cart_id)
    if (
        cart is None
        or cart.status != CartStatus.ACTIVE.value
        or not cart.items
        or _cart_hash(user, cart, confirmation.delivery_address)
        != confirmation.cart_hash
    ):
        raise AppError(
            "CONFIRMATION_CART_CHANGED",
            "The cart changed since preview. Preview again before placing.",
            status=409,
        )
    restaurant = _validate_cart_for_order(db, user, cart, at)
    view = cart_out(db, user, cart, at)
    pricing = quote(view["subtotal_paise"])

    # Atomic claim: exactly one concurrent request can flip used_at.
    claim = db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.id == confirmation.id,
            OrderConfirmation.user_id == user.id,
            OrderConfirmation.used_at.is_(None),
        )
        .values(used_at=datetime.now(timezone.utc))
    )
    if claim.rowcount != 1:
        db.rollback()
        raise AppError(
            "CONFIRMATION_ALREADY_USED",
            "This confirmation was already used to place an order.",
            status=409,
        )

    order = Order(
        user_id=user.id,
        restaurant_id=restaurant.id,
        confirmation_id=confirmation.id,
        status=OrderStatus.PLACED.value,
        subtotal_paise=pricing["subtotal_paise"],
        delivery_fee_paise=pricing["delivery_fee_paise"],
        tax_paise=pricing["tax_paise"],
        total_paise=pricing["total_paise"],
        delivery_address=confirmation.delivery_address,
    )
    db.add(order)
    db.flush()
    for item in cart.items:
        db.add(OrderItem(
            order_id=order.id,
            dish_id=item.dish_id,
            name_snapshot=item.dish.name,
            diet_category=item.dish.diet_category,
            allergens_snapshot=list(item.dish.allergens or []),
            quantity=item.quantity,
            unit_price_paise=item.unit_price_paise,
        ))
    cart.status = CartStatus.CHECKED_OUT.value
    db.commit()
    db.refresh(order)
    return order_out(db, order)


def advance_status(db: Session, order: Order,
                   now: datetime | None = None) -> Order:
    """Lazy simulator: status from elapsed time, monotonic, never un-cancels."""
    if order.status in (OrderStatus.CANCELLED.value, OrderStatus.DELIVERED.value):
        return order
    elapsed = ((now or datetime.now(timezone.utc)) - _utc(order.placed_at)).total_seconds()
    stage = 0
    for threshold in settings.order_sim_seconds:
        if elapsed >= threshold:
            stage += 1
    new_status = _LIFECYCLE[min(stage, len(_LIFECYCLE) - 1)].value
    if _LIFECYCLE.index(OrderStatus(new_status)) > _LIFECYCLE.index(
        OrderStatus(order.status)
    ):
        order.status = new_status
        order.status_updated_at = now or datetime.now(timezone.utc)
        db.commit()
        db.refresh(order)
    return order


def track_order(db: Session, user: User, data: TrackOrderIn) -> dict:
    if data.order_id is not None:
        order = db.scalar(
            select(Order).where(Order.id == data.order_id, Order.user_id == user.id)
        )
        if order is None:
            raise not_found("Order")
    else:
        order = db.scalar(
            select(Order)
            .where(
                Order.user_id == user.id,
                Order.status.notin_(
                    [OrderStatus.DELIVERED.value, OrderStatus.CANCELLED.value]
                ),
            )
            .order_by(Order.placed_at.desc())
        )
        if order is None:
            raise AppError("NO_ACTIVE_ORDER", "You have no active order to track.",
                           status=404)
    advance_status(db, order)
    out = order_out(db, order)
    placed = _utc(order.placed_at)
    history = [{"status": OrderStatus.PLACED.value, "at": placed.isoformat()}]
    for i, threshold in enumerate(settings.order_sim_seconds):
        stage_status = _LIFECYCLE[i + 1]
        if _LIFECYCLE.index(OrderStatus(order.status)) >= i + 1 and \
                order.status != OrderStatus.CANCELLED.value:
            history.append({
                "status": stage_status.value,
                "at": (placed + timedelta(seconds=threshold)).isoformat(),
            })
    if order.status == OrderStatus.CANCELLED.value and order.cancelled_at:
        history.append({"status": "CANCELLED",
                        "at": _utc(order.cancelled_at).isoformat()})
    out["status_history"] = history
    return out


def cancel_order(db: Session, user: User, data: CancelOrderIn) -> dict:
    order = db.scalar(
        select(Order).where(Order.id == data.order_id, Order.user_id == user.id)
    )
    if order is None:
        raise not_found("Order")
    advance_status(db, order)
    if order.status not in (OrderStatus.PLACED.value, OrderStatus.ACCEPTED.value):
        raise AppError(
            "ORDER_NOT_CANCELLABLE",
            f"This order is {order.status} and can no longer be cancelled.",
            status=409,
            details={"status": order.status},
        )
    order.status = OrderStatus.CANCELLED.value
    order.cancelled_at = datetime.now(timezone.utc)
    order.status_updated_at = order.cancelled_at
    db.commit()
    return {"order_id": str(order.id), "status": order.status}


def list_orders(db: Session, user: User, limit: int = 20) -> dict:
    orders = list(
        db.scalars(
            select(Order)
            .where(Order.user_id == user.id)
            .order_by(Order.placed_at.desc())
            .limit(limit)
        )
    )
    for order in orders:
        advance_status(db, order)
    return {"orders": [order_out(db, o) for o in orders]}
