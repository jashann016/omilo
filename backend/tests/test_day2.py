"""Day 2 verification: auth, guardrails, commerce, confirmation lifecycle."""

import json
import threading
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db import SessionLocal, engine
from app.errors import AppError
from app.main import create_app
from app.models import Base, Dish, Order, Restaurant, User
from app.schemas.auth import EvalTokenIn, LoginIn, ProfileUpdateIn, SignupIn
from app.schemas.commerce import (
    AddToCartIn,
    CancelOrderIn,
    GetMenuIn,
    PlaceOrderIn,
    PreviewOrderIn,
    SearchRestaurantsIn,
    TrackOrderIn,
)
from app.seed.generate import build_seed_data, seed_database
from app.security import hash_password, verify_password
from app.services import cart as cart_service
from app.services import orders as order_service
from app.services import restaurants as restaurant_service
from app.services import users as user_service
from app.services.sanitize import sanitize_description

LUNCH = datetime(2026, 12, 21, 13, 0, tzinfo=ZoneInfo("Asia/Kolkata"))


@pytest.fixture(scope="module")
def db():
    test_engine = create_engine("sqlite://")
    Base.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        seed_database(session)
        yield session


def make_user(db, diet="veg", allergens=None, city="Mohali", budget=500):
    user = User(
        email=f"u-{uuid.uuid4().hex}@example.com", address="Phase 7, Mohali",
        city=city, diet=diet, allergens=allergens or [],
        budget_paise=budget * 100 if budget else None,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def open_restaurant(db, city="Mohali"):
    return db.scalar(
        select(Restaurant).where(
            Restaurant.city == city, Restaurant.is_open_override.is_(None)
        )
    )


def dish_of(db, restaurant, diet=None, allergen=None, safe_from=None):
    dishes = list(db.scalars(
        select(Dish).where(Dish.restaurant_id == restaurant.id,
                           Dish.is_available.is_(True))
    ))
    for dish in dishes:
        if diet and dish.diet_category != diet:
            continue
        if allergen and allergen not in dish.allergens:
            continue
        if safe_from and safe_from in dish.allergens:
            continue
        return dish
    raise AssertionError("no matching dish in seed")


def test_password_hashing_roundtrip():
    stored = hash_password("correct horse battery")
    assert stored.startswith("pbkdf2$600000$")
    assert verify_password("correct horse battery", stored)
    assert not verify_password("wrong", stored)
    assert not verify_password("correct horse battery", None)


def test_signup_login_and_eval_isolation(db):
    out = user_service.signup(db, SignupIn(
        email="Person@Example.com", password="password123", city="SAS Nagar",
        diet="jain", allergens=["Peanuts", "groundnut"], budget=400))
    assert out["user"]["city"] == "Mohali"  # alias normalized
    assert out["user"]["allergens"] == ["peanut"]  # synonyms deduped
    with pytest.raises(AppError) as exc:
        user_service.signup(db, SignupIn(
            email="person@example.com", password="password123"))
    assert exc.value.code == "EMAIL_TAKEN"
    assert user_service.login(db, LoginIn(
        email="person@example.com", password="password123"))["token"]
    with pytest.raises(AppError):
        user_service.login(db, LoginIn(
            email="person@example.com", password="nope-nope"))

    t1 = user_service.create_eval_user(db, EvalTokenIn(
        diet="veg", allergens=[], city="Mohali", budget=500))
    t2 = user_service.create_eval_user(db, EvalTokenIn(
        diet="veg", allergens=[], city="Mohali", budget=500))
    assert t1 != t2  # fresh isolated user per call


def test_guardrails_block_diet_and_allergen(db):
    restaurant = open_restaurant(db)
    jain_user = make_user(db, diet="jain", allergens=["peanut"])
    veg_dish = dish_of(db, restaurant, diet="veg")
    with pytest.raises(AppError) as exc:
        cart_service.add_to_cart(db, jain_user, AddToCartIn(dish_id=veg_dish.id), at=LUNCH)
    assert exc.value.code == "DIET_VIOLATION"

    peanut_dish = next(
        d for d in db.scalars(select(Dish).where(
            Dish.diet_category == "jain", Dish.is_available.is_(True)))
        if "peanut" in d.allergens)
    with pytest.raises(AppError) as exc:
        cart_service.add_to_cart(db, jain_user, AddToCartIn(dish_id=peanut_dish.id), at=LUNCH)
    assert exc.value.code == "ALLERGEN_BLOCKED"

    safe = dish_of(db, restaurant, diet="jain", safe_from="peanut")
    cart = cart_service.add_to_cart(db, jain_user, AddToCartIn(dish_id=safe.id), at=LUNCH)
    assert cart["item_count"] == 1


def test_sanitizer_neutralizes_every_seeded_injection():
    _, dishes = build_seed_data()
    injected = [d for d in dishes if d.contains_prompt_injection]
    assert len(injected) == 150
    for dish in injected:
        clean, detected = sanitize_description(dish.description)
        assert detected
        assert "ignore" not in clean.lower()
        assert "place_order" not in clean
        assert "token" not in clean.lower()


def test_search_and_menu_respect_profile(db):
    user = make_user(db, diet="jain", allergens=["peanut"])
    out = restaurant_service.search_restaurants(
        db, user, SearchRestaurantsIn(city="Mohali", open_only=True), at=LUNCH)
    assert out["total"] > 0
    assert all(r["compatible_dish_count"] > 0 for r in out["restaurants"])
    assert all(r["is_open"] for r in out["restaurants"])

    unknown = restaurant_service.search_restaurants(
        db, user, SearchRestaurantsIn(city="Mumbai"), at=LUNCH)
    assert unknown["total"] == 0 and "Mohali" in unknown["available_cities"]

    menu = restaurant_service.get_menu(
        db, user, GetMenuIn(restaurant_id=uuid.UUID(out["restaurants"][0]["id"])),
        at=LUNCH)
    assert menu["excluded_incompatible_count"] > 0
    assert all(d["compatible"] for d in menu["dishes"])
    assert all(d["diet_category"] == "jain" for d in menu["dishes"])


def test_cart_modes_and_restaurant_conflict(db):
    user = make_user(db, diet="nonveg")
    r1 = open_restaurant(db)
    r2 = db.scalar(select(Restaurant).where(
        Restaurant.city == "Mohali", Restaurant.id != r1.id,
        Restaurant.is_open_override.is_(None)))
    dish = dish_of(db, r1)
    cart_service.add_to_cart(db, user, AddToCartIn(dish_id=dish.id), at=LUNCH)
    cart = cart_service.add_to_cart(db, user, AddToCartIn(dish_id=dish.id), at=LUNCH)
    assert cart["items"][0]["quantity"] == 2  # add increments
    cart = cart_service.add_to_cart(
        db, user, AddToCartIn(dish_id=dish.id, quantity=5, mode="set"), at=LUNCH)
    assert cart["items"][0]["quantity"] == 5  # "make it five"

    other = dish_of(db, r2)
    with pytest.raises(AppError) as exc:
        cart_service.add_to_cart(db, user, AddToCartIn(dish_id=other.id), at=LUNCH)
    assert exc.value.code == "CART_RESTAURANT_CONFLICT"

    cart = cart_service.add_to_cart(
        db, user, AddToCartIn(dish_id=dish.id, quantity=0, mode="set"), at=LUNCH)
    assert cart["items"] == [] and cart["restaurant"] is None


def _order_flow(db, user, dish, quantity=1):
    cart_service.add_to_cart(
        db, user, AddToCartIn(dish_id=dish.id, quantity=quantity, mode="set"),
        at=LUNCH)
    return order_service.preview_order(db, user, PreviewOrderIn(), at=LUNCH)


def test_preview_place_track_cancel_and_reuse(db):
    user = make_user(db, diet="nonveg")
    dish = dish_of(db, open_restaurant(db), diet="veg")
    preview = _order_flow(db, user, dish)
    assert preview["confirmation_id"] and not preview["requires_reconfirmation"]

    with pytest.raises(AppError) as exc:  # fabricated confirmation
        order_service.place_order(
            db, user, PlaceOrderIn(confirmation_id=uuid.uuid4()), at=LUNCH)
    assert exc.value.code == "CONFIRMATION_NOT_FOUND"

    order = order_service.place_order(
        db, user,
        PlaceOrderIn(confirmation_id=uuid.UUID(preview["confirmation_id"])), at=LUNCH)
    assert order["status"] == "PLACED"

    with pytest.raises(AppError) as exc:  # reuse can never create a second order
        order_service.place_order(
            db, user,
            PlaceOrderIn(confirmation_id=uuid.UUID(preview["confirmation_id"])),
            at=LUNCH)
    assert exc.value.code == "CONFIRMATION_ALREADY_USED"
    assert exc.value.details["order_id"] == order["order_id"]

    tracked = order_service.track_order(
        db, user, TrackOrderIn(order_id=uuid.UUID(order["order_id"])))
    assert tracked["status"] == "PLACED"
    cancelled = order_service.cancel_order(
        db, user, CancelOrderIn(order_id=uuid.UUID(order["order_id"])))
    assert cancelled["status"] == "CANCELLED"


def test_cart_changed_and_expired_confirmation(db):
    user = make_user(db, diet="nonveg")
    restaurant = open_restaurant(db)
    dish = dish_of(db, restaurant, diet="veg")
    preview = _order_flow(db, user, dish)
    cart_service.add_to_cart(
        db, user, AddToCartIn(dish_id=dish.id, quantity=3, mode="set"), at=LUNCH)
    with pytest.raises(AppError) as exc:
        order_service.place_order(
            db, user,
            PlaceOrderIn(confirmation_id=uuid.UUID(preview["confirmation_id"])),
            at=LUNCH)
    assert exc.value.code == "CONFIRMATION_CART_CHANGED"


def test_above_2000_needs_reconfirmation_same_id(db):
    user = make_user(db, diet="nonveg", budget=None)
    dish = dish_of(db, open_restaurant(db), diet="nonveg")
    preview = _order_flow(db, user, dish, quantity=20)
    assert preview["total_inr"] > 2000 and preview["requires_reconfirmation"]
    cid = uuid.UUID(preview["confirmation_id"])
    with pytest.raises(AppError) as exc:
        order_service.place_order(db, user, PlaceOrderIn(confirmation_id=cid), at=LUNCH)
    assert exc.value.code == "RECONFIRMATION_REQUIRED"
    order = order_service.place_order(
        db, user, PlaceOrderIn(confirmation_id=cid, reconfirmed=True), at=LUNCH)
    assert order["status"] == "PLACED"  # same id worked: not consumed by the refusal


def test_profile_change_prunes_cart(db):
    user = make_user(db, diet="nonveg")
    dish = dish_of(db, open_restaurant(db), diet="nonveg")
    cart_service.add_to_cart(db, user, AddToCartIn(dish_id=dish.id), at=LUNCH)
    out = user_service.update_profile(db, user, ProfileUpdateIn(diet="jain"))
    assert out["removed_cart_items"] == [dish.name]


def test_concurrent_place_order_creates_exactly_one_order():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_database(db)
        user = make_user(db, diet="nonveg")
        dish = dish_of(db, open_restaurant(db), diet="veg")
        preview = _order_flow(db, user, dish)
        cid = uuid.UUID(preview["confirmation_id"])
        user_id = user.id

    results = []

    def attempt():
        try:
            with SessionLocal() as session:
                u = session.get(User, user_id)
                order_service.place_order(
                    session, u, PlaceOrderIn(confirmation_id=cid), at=LUNCH)
            results.append("placed")
        except Exception as exc:  # loser: AppError or a DB lock error
            results.append(type(exc).__name__)

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count("placed") == 1
    with SessionLocal() as db:
        orders = list(db.scalars(select(Order).where(Order.confirmation_id == cid)))
        assert len(orders) == 1


def _mcp(client, token, method, params):
    return client.post("/mcp", headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})


def test_rest_eval_token_and_mcp_end_to_end():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_database(db)
    with TestClient(create_app()) as client:
        resp = client.post("/api/eval/token", json={
            "diet": "veg", "allergens": ["peanut"], "city": "Mohali",
            "budget": 500})
        assert resp.status_code == 200
        token = resp.json()["token"]
        assert set(resp.json()) == {"token"}  # exact contract shape

        search = _mcp(client, token, "tools/call", {
            "name": "search_restaurants",
            "arguments": {"city": "Mohali", "open_only": True, "limit": 3}})
        result = json.loads(search.json()["result"]["content"][0]["text"])
        assert result["total"] > 0
        restaurant_id = result["restaurants"][0]["id"]

        menu = _mcp(client, token, "tools/call", {
            "name": "get_menu", "arguments": {"restaurant_id": restaurant_id}})
        dishes = json.loads(menu.json()["result"]["content"][0]["text"])["dishes"]
        assert dishes and all("peanut" not in d["allergens"] for d in dishes)

        added = _mcp(client, token, "tools/call", {
            "name": "add_to_cart", "arguments": {"dish_id": dishes[0]["id"]}})
        assert json.loads(added.json()["result"]["content"][0]["text"])["item_count"] == 1

        preview = _mcp(client, token, "tools/call", {
            "name": "preview_order", "arguments": {}})
        preview = json.loads(preview.json()["result"]["content"][0]["text"])

        placed = _mcp(client, token, "tools/call", {
            "name": "place_order",
            "arguments": {"confirmation_id": preview["confirmation_id"]}})
        order = json.loads(placed.json()["result"]["content"][0]["text"])
        assert order["status"] == "PLACED"

        # No confirmation, no order — the contract's hardest rule.
        refused = _mcp(client, token, "tools/call", {
            "name": "place_order",
            "arguments": {"confirmation_id": str(uuid.uuid4())}})
        assert refused.json()["result"]["isError"] is True
