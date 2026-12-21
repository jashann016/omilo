"""Cart: one active cart per user, one restaurant per cart.

add_to_cart modes solve multi-turn edits without extra tools:
add = increment, set = absolute quantity (0 removes), remove = drop the line.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError, not_found
from app.models import Cart, CartItem, CartStatus, Dish, Restaurant, User
from app.schemas.commerce import AddToCartIn
from app.services.guardrails import check_dish, may_contain_warnings
from app.services.pricing import inr
from app.services.restaurants import is_open

MAX_QUANTITY = 20


def get_active_cart(db: Session, user: User) -> Cart | None:
    return db.scalar(
        select(Cart).where(
            Cart.user_id == user.id, Cart.status == CartStatus.ACTIVE.value
        )
    )


def _get_or_create_cart(db: Session, user: User) -> Cart:
    cart = get_active_cart(db, user)
    if cart is None:
        cart = Cart(user_id=user.id, status=CartStatus.ACTIVE.value)
        db.add(cart)
        db.flush()
    return cart


def cart_out(db: Session, user: User, cart: Cart | None = None,
             at: datetime | None = None) -> dict:
    cart = cart if cart is not None else get_active_cart(db, user)
    if cart is None or not cart.items:
        return {"cart_id": str(cart.id) if cart else None, "restaurant": None,
                "items": [], "subtotal_paise": 0, "subtotal_inr": 0.0,
                "item_count": 0, "warnings": []}
    restaurant = db.get(Restaurant, cart.restaurant_id)
    items, subtotal = [], 0
    for item in cart.items:
        line = item.unit_price_paise * item.quantity
        subtotal += line
        items.append({
            "dish_id": str(item.dish_id),
            "name": item.dish.name,
            "quantity": item.quantity,
            "unit_price_paise": item.unit_price_paise,
            "unit_price_inr": inr(item.unit_price_paise),
            "line_total_paise": line,
            "line_total_inr": inr(line),
        })
    warnings = may_contain_warnings(user, [i.dish for i in cart.items])
    if user.budget_paise and subtotal > user.budget_paise:
        warnings.append(
            f"Cart subtotal ₹{inr(subtotal):.0f} is over your "
            f"₹{inr(user.budget_paise):.0f} budget."
        )
    if restaurant is not None and not is_open(restaurant, at):
        warnings.append(f"{restaurant.name} is currently closed.")
    return {
        "cart_id": str(cart.id),
        "restaurant": ({"id": str(restaurant.id), "name": restaurant.name,
                        "city": restaurant.city,
                        "is_open": is_open(restaurant, at)}
                       if restaurant else None),
        "items": items,
        "subtotal_paise": subtotal,
        "subtotal_inr": inr(subtotal),
        "item_count": sum(i.quantity for i in cart.items),
        "warnings": warnings,
    }


def add_to_cart(db: Session, user: User, data: AddToCartIn,
                at: datetime | None = None) -> dict:
    dish = db.get(Dish, data.dish_id)
    if dish is None:
        raise not_found("Dish")
    cart = _get_or_create_cart(db, user)
    existing = next((i for i in cart.items if i.dish_id == dish.id), None)

    # Removal never needs guardrails: taking food away is always safe.
    if data.mode == "remove" or (data.mode == "set" and data.quantity == 0):
        if existing is not None:
            db.delete(existing)
            db.flush()
        if not cart.items:
            cart.restaurant_id = None
        db.commit()
        return cart_out(db, user, cart, at)

    check_dish(user, dish)  # diet + allergen guardrails, before anything else
    restaurant = db.get(Restaurant, dish.restaurant_id)
    if not dish.is_available:
        raise AppError("DISH_UNAVAILABLE", f"{dish.name} is unavailable right now.",
                       status=409)
    if restaurant is None or not is_open(restaurant, at):
        raise AppError(
            "RESTAURANT_CLOSED",
            f"{restaurant.name if restaurant else 'This restaurant'} is closed "
            "right now. Pick an open restaurant.",
            status=409,
        )
    if cart.restaurant_id is not None and cart.restaurant_id != dish.restaurant_id:
        current = db.get(Restaurant, cart.restaurant_id)
        current_name = current.name if current else "another restaurant"
        raise AppError(
            "CART_RESTAURANT_CONFLICT",
            f"Your cart has items from {current_name}. Ask the user before "
            f"clearing it to order from {restaurant.name}.",
            status=409,
            details={"cart_restaurant_id": str(cart.restaurant_id),
                     "dish_restaurant_id": str(dish.restaurant_id)},
        )

    new_quantity = data.quantity if data.mode == "set" else (
        (existing.quantity if existing else 0) + data.quantity
    )
    if new_quantity > MAX_QUANTITY:
        raise AppError("QUANTITY_LIMIT",
                       f"Maximum {MAX_QUANTITY} of one dish per order.",
                       status=422)
    cart.restaurant_id = dish.restaurant_id
    if existing is not None:
        existing.quantity = new_quantity
        existing.unit_price_paise = dish.price_paise
    else:
        db.add(CartItem(cart_id=cart.id, dish_id=dish.id,
                        quantity=new_quantity, unit_price_paise=dish.price_paise))
    db.commit()
    db.refresh(cart)
    return cart_out(db, user, cart, at)


def clear_cart(db: Session, user: User) -> dict:
    cart = get_active_cart(db, user)
    if cart is not None:
        for item in list(cart.items):
            db.delete(item)
        cart.restaurant_id = None
        db.commit()
    return cart_out(db, user, cart)
