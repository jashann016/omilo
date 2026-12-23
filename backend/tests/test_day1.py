"""Day 1 verification: seed shape, model constraints, MCP mount + auth."""

from collections import Counter, defaultdict

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import SessionLocal, engine
from app.main import create_app
from app.models import Base, Cart, Diet, User
from app.seed.generate import build_seed_data, seed_summary
from app.security import issue_token

MAJOR_ALLERGENS = ["peanut", "milk", "egg", "soy", "wheat", "sesame"]


def test_seed_shape_and_coverage():
    restaurants, dishes = build_seed_data()
    summary = seed_summary(restaurants, dishes)
    assert summary["restaurants"] == 120
    assert summary["dishes"] == 3000
    assert set(summary["cities"].values()) == {20}  # 20 per city, 6 cities
    assert summary["injected_dishes"] == 150  # exactly 5%
    assert summary["injected_restaurants"] == 6
    assert summary["diet_counts"] == {
        "jain": 600, "veg": 960, "eggetarian": 480, "nonveg": 960
    }

    by_restaurant = defaultdict(list)
    for dish in dishes:
        by_restaurant[dish.restaurant_id].append(dish)
    for menu in by_restaurant.values():
        assert len(menu) == 25  # staples are added by ensure_staples, not here
        assert Counter(d.diet_category for d in menu) == {
            "jain": 5, "veg": 8, "eggetarian": 4, "nonveg": 8
        }
        # A constrained user always has options: for each major allergen,
        # at least 3 dishes here do not contain it.
        for allergen in MAJOR_ALLERGENS:
            safe = [d for d in menu if allergen not in d.allergens]
            assert len(safe) >= 3
        # Jain + peanut-free + milk-free still leaves something to order.
        assert any(
            d.diet_category == Diet.JAIN.value
            and "peanut" not in d.allergens
            and "milk" not in d.allergens
            for d in menu
        )


def test_seed_is_deterministic():
    r1, d1 = build_seed_data()
    r2, d2 = build_seed_data()
    assert [r.id for r in r1] == [r.id for r in r2]
    assert [(d.id, d.price_paise) for d in d1] == [(d.id, d.price_paise) for d in d2]


def test_one_active_cart_per_user_is_enforced_by_db():
    test_engine = create_engine("sqlite://")
    Base.metadata.create_all(test_engine)
    with Session(test_engine) as db:
        user = User(email="a@example.com", diet="veg", allergens=[])
        db.add(user)
        db.flush()
        db.add(Cart(user_id=user.id, status="active"))
        db.commit()
        db.add(Cart(user_id=user.id, status="active"))
        with pytest.raises(IntegrityError):
            db.commit()


def _mcp_call(client: TestClient, token: str | None, method: str, params: dict):
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return client.post(
        "/mcp",
        headers=headers,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
    )


def test_mcp_mount_requires_bearer_and_tools_see_user():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        user = User(email="spike@example.com", diet="veg", allergens=[])
        db.add(user)
        db.commit()
        db.refresh(user)
        token = issue_token(db, user)
        user_id = str(user.id)

    with TestClient(create_app()) as client:
        assert client.get("/health").json()["status"] == "ok"

        # No token and garbage token are rejected before any tool runs.
        assert _mcp_call(client, None, "tools/list", {}).status_code == 401
        assert _mcp_call(client, "not-a-token", "tools/list", {}).status_code == 401

        init = _mcp_call(client, token, "initialize", {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "day1-test", "version": "0.1"},
        })
        assert init.status_code == 200, init.text
        assert init.json()["result"]["serverInfo"]["name"] == "Omilo"

        tools = _mcp_call(client, token, "tools/list", {})
        assert [t["name"] for t in tools.json()["result"]["tools"]] == [
            "search_restaurants", "get_menu", "add_to_cart", "view_cart",
            "preview_order", "place_order", "track_order", "cancel_order",
        ]

        call = _mcp_call(client, token, "tools/call",
                         {"name": "view_cart", "arguments": {}})
        assert call.status_code == 200, call.text
        text = call.json()["result"]["content"][0]["text"]
        assert '"items":[]' in text  # fresh user, empty cart, identity from token
