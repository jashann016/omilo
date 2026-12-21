"""REST routes: thin doors over services. No business logic here."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db import get_db
from app.models import User
from app.schemas.auth import (
    EvalTokenIn,
    EvalTokenOut,
    LoginIn,
    ProfileUpdateIn,
    SignupIn,
)
from app.schemas.commerce import (
    AddToCartIn,
    CancelOrderIn,
    GetMenuIn,
    PlaceOrderIn,
    PreviewOrderIn,
    SearchRestaurantsIn,
    TrackOrderIn,
)
from app.services import cart as cart_service
from app.services import orders as order_service
from app.services import restaurants as restaurant_service
from app.services import users as user_service

router = APIRouter(prefix="/api")


@router.post("/auth/signup", status_code=201)
def signup(data: SignupIn, db: Session = Depends(get_db)):
    return user_service.signup(db, data)


@router.post("/auth/login")
def login(data: LoginIn, db: Session = Depends(get_db)):
    return user_service.login(db, data)


@router.get("/profile")
def get_profile(user: User = Depends(current_user)):
    return {"user": user_service.profile_out(user)}


@router.patch("/profile")
def update_profile(data: ProfileUpdateIn, user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    return user_service.update_profile(db, user, data)


@router.post("/eval/token", response_model=EvalTokenOut)
def eval_token(data: EvalTokenIn, db: Session = Depends(get_db)):
    """Exact contract: fresh isolated user, returns {"token": "..."}."""
    return EvalTokenOut(token=user_service.create_eval_user(db, data))


@router.get("/restaurants")
def search_restaurants(
    query: str | None = None, city: str | None = None,
    cuisine: str | None = None, veg_only: bool = False,
    min_rating: float | None = None, max_price_inr: int | None = None,
    max_eta_min: int | None = None, open_only: bool = False,
    sort: str = "relevance", limit: int = Query(default=10, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    data = SearchRestaurantsIn(
        query=query, city=city, cuisine=cuisine, veg_only=veg_only,
        min_rating=min_rating, max_price_inr=max_price_inr,
        max_eta_min=max_eta_min, open_only=open_only, sort=sort,
        limit=limit, offset=offset,
    )
    return restaurant_service.search_restaurants(db, user, data)


@router.get("/restaurants/{restaurant_id}/menu")
def get_menu(restaurant_id: uuid.UUID, query: str | None = None,
             category: str | None = None, include_incompatible: bool = False,
             limit: int = Query(default=50, ge=1, le=100),
             offset: int = Query(default=0, ge=0),
             user: User = Depends(current_user), db: Session = Depends(get_db)):
    data = GetMenuIn(restaurant_id=restaurant_id, query=query, category=category,
                     include_incompatible=include_incompatible,
                     limit=limit, offset=offset)
    return restaurant_service.get_menu(db, user, data)


@router.get("/cart")
def view_cart(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return cart_service.cart_out(db, user)


@router.post("/cart/items")
def add_to_cart(data: AddToCartIn, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    return cart_service.add_to_cart(db, user, data)


@router.delete("/cart")
def clear_cart(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return cart_service.clear_cart(db, user)


@router.post("/orders/preview")
def preview_order(data: PreviewOrderIn, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    return order_service.preview_order(db, user, data)


@router.post("/orders", status_code=201)
def place_order(data: PlaceOrderIn, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    return order_service.place_order(db, user, data)


@router.get("/orders")
def list_orders(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return order_service.list_orders(db, user)


@router.get("/orders/{order_id}")
def track_order(order_id: uuid.UUID, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    return order_service.track_order(db, user, TrackOrderIn(order_id=order_id))


@router.post("/orders/{order_id}/cancel")
def cancel_order(order_id: uuid.UUID, data: CancelOrderIn | None = None,
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    return order_service.cancel_order(
        db, user, CancelOrderIn(order_id=order_id, reason=data.reason if data else None)
    )
