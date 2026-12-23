"""Users: signup, login, profile, eval-token users.

Profile edits bump profile_version (invalidating outstanding confirmations,
whose cart_hash includes it) and prune cart items that now violate the new
diet/allergens — no stale-cart loophole.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError, not_found
from app.models import Cart, CartStatus, User
from app.schemas.auth import EvalTokenIn, LoginIn, ProfileUpdateIn, SignupIn
from app.security import hash_password, issue_token, verify_password
from app.services.guardrails import (
    incompatibility_reasons,
    normalize_allergens,
    normalize_city,
)
from app.services.pricing import inr


def profile_out(user: User) -> dict:
    return {
        "id": str(user.id),
        "email": user.email,
        "name": user.name,
        "address": user.address,
        "city": user.city,
        "diet": user.diet,
        "allergens": list(user.allergens or []),
        "budget_inr": inr(user.budget_paise) if user.budget_paise else None,
        "is_eval": user.is_eval,
    }


def get_user(db: Session, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise not_found("User")
    return user


def signup(db: Session, data: SignupIn) -> dict:
    email = data.email.strip().lower()
    if "@" not in email:
        raise AppError("INVALID_EMAIL", "Enter a valid email address.", status=422)
    if db.scalar(select(User).where(User.email == email)):
        raise AppError("EMAIL_TAKEN", "An account with this email already exists.",
                       status=409)
    user = User(
        email=email,
        password_hash=hash_password(data.password),
        name=data.name,
        address=data.address,
        city=normalize_city(data.city),
        diet=data.diet,
        allergens=normalize_allergens(data.allergens),
        budget_paise=data.budget * 100 if data.budget else None,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"token": issue_token(db, user), "user": profile_out(user)}


def login(db: Session, data: LoginIn) -> dict:
    user = db.scalar(select(User).where(User.email == data.email.strip().lower()))
    if user is None or not verify_password(data.password, user.password_hash):
        raise AppError("INVALID_CREDENTIALS", "Email or password is incorrect.",
                       status=401)
    return {"token": issue_token(db, user), "user": profile_out(user)}


def create_eval_user(db: Session, data: EvalTokenIn) -> str:
    """POST /api/eval/token: a fresh isolated user per call, token returned."""
    user = User(
        email=f"eval-{uuid.uuid4().hex}@oxieats.local",
        password_hash=None,
        address="Sector 70",  # demo address that reads like a real one
        city=normalize_city(data.city),
        diet=data.diet,
        allergens=normalize_allergens(data.allergens),
        budget_paise=data.budget * 100 if data.budget else None,
        is_eval=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return issue_token(db, user, scope="eval", ttl_days=30)


def update_profile(db: Session, user: User, data: ProfileUpdateIn) -> dict:
    updates = data.model_dump(exclude_unset=True)
    if "city" in updates:
        updates["city"] = normalize_city(updates["city"])
    if "allergens" in updates and updates["allergens"] is not None:
        updates["allergens"] = normalize_allergens(updates["allergens"])
    if "budget" in updates:
        budget = updates.pop("budget")
        updates["budget_paise"] = budget * 100 if budget else None
    for field, value in updates.items():
        setattr(user, field, value)
    user.profile_version += 1

    removed: list[str] = []
    cart = db.scalar(
        select(Cart).where(
            Cart.user_id == user.id, Cart.status == CartStatus.ACTIVE.value
        )
    )
    if cart is not None:
        for item in list(cart.items):
            if incompatibility_reasons(user, item.dish):
                removed.append(item.dish.name)
                db.delete(item)
        db.flush()
        if not cart.items:
            cart.restaurant_id = None
    db.commit()
    db.refresh(user)
    return {"user": profile_out(user), "removed_cart_items": removed}
