"""Restaurant search + menu. Descriptions leave here sanitized, always.

Search only returns restaurants with at least one dish this user may eat —
recommending a place where everything is blocked wastes the agent's turns.
ETA = prep_time + travel_time, travel at an assumed 25 km/h average.
"""

from __future__ import annotations

import math
from datetime import datetime, time
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import not_found
from app.models import DIET_RANK, Diet, Dish, Restaurant, User
from app.schemas.commerce import GetMenuIn, SearchRestaurantsIn
from app.services.guardrails import (
    CITIES,
    incompatibility_reasons,
    is_compatible,
    normalize_city,
)
from app.services.pricing import inr
from app.services.sanitize import sanitize_description

IST = ZoneInfo("Asia/Kolkata")
# Catalogue is seed data: cache it in memory so buttons stop waiting on
# cross-region database round trips. Refreshed every 10 minutes.
import time as _time
_CATALOGUE: dict = {"at": 0.0, "restaurants": [], "dishes": {}}

def _catalogue(db):
    if _time.time() - _CATALOGUE["at"] > 600 or not _CATALOGUE["restaurants"]:
        rests = list(db.scalars(select(Restaurant)))
        dishes: dict = {}
        for d in db.scalars(select(Dish)):
            dishes.setdefault(d.restaurant_id, []).append(d)
        for obj in rests + [d for v in dishes.values() for d in v]:
            db.expunge(obj)
        _CATALOGUE.update(at=_time.time(), restaurants=rests, dishes=dishes)
    return _CATALOGUE["restaurants"], _CATALOGUE["dishes"]
AVG_SPEED_KMH = 25


def now_ist() -> datetime:
    return datetime.now(IST)


def is_open(restaurant: Restaurant, at: datetime | None = None) -> bool:
    if restaurant.is_open_override is not None:
        return restaurant.is_open_override
    current: time = (at or now_ist()).timetz().replace(tzinfo=None)
    if restaurant.close_time > restaurant.open_time:  # normal hours
        return restaurant.open_time <= current < restaurant.close_time
    return current >= restaurant.open_time or current < restaurant.close_time  # overnight


def eta_minutes(restaurant: Restaurant) -> tuple[int, int, int]:
    travel = math.ceil(restaurant.distance_km / AVG_SPEED_KMH * 60)
    return restaurant.prep_time_min + travel, restaurant.prep_time_min, travel


def restaurant_summary(
    user: User, restaurant: Restaurant, dishes: list[Dish], at: datetime | None = None
) -> dict:
    compatible = [d for d in dishes if d.is_available and is_compatible(user, d)]
    eta, prep, travel = eta_minutes(restaurant)
    description, injected = sanitize_description(restaurant.description)
    return {
        "id": str(restaurant.id),
        "name": restaurant.name,
        "city": restaurant.city,
        "cuisines": list(restaurant.cuisines or []),
        "rating": restaurant.rating,
        "is_open": is_open(restaurant, at),
        "eta_minutes": eta,
        "prep_time_min": prep,
        "travel_time_min": travel,
        "compatible_dish_count": len(compatible),
        "min_compatible_price_inr": (
            inr(min(d.price_paise for d in compatible)) if compatible else None
        ),
        "untrusted_description": description,
        "injection_detected": injected,
    }


def search_restaurants(
    db: Session, user: User, data: SearchRestaurantsIn, at: datetime | None = None
) -> dict:
    city = normalize_city(data.city) or user.city
    all_restaurants, dishes_by_restaurant = _catalogue(db)
    restaurants = [r for r in all_restaurants if not city or r.city == city]

    results = []
    for restaurant in restaurants:
        dishes = dishes_by_restaurant.get(restaurant.id, [])
        summary = restaurant_summary(user, restaurant, dishes, at)
        if summary["compatible_dish_count"] == 0:
            continue
        if data.query:
            q = data.query.lower()
            haystack = " ".join(
                [restaurant.name, *restaurant.cuisines,
                 *[d.name for d in dishes]]
            ).lower()
            if q not in haystack:
                continue
            # Tell the caller WHICH safe dishes matched, with prices, so an
            # agent can add one straight away instead of opening every menu
            # and burning its tool-step budget. Compatible dishes only:
            # search must never advertise a dish the guardrails would block.
            words = [w for w in q.split() if len(w) > 2]
            matching = [
                d for d in dishes
                if d.is_available and is_compatible(user, d)
                and any(w in d.name.lower() for w in words)
            ]
            matching.sort(key=lambda d: d.price_paise)
            summary["matching_dishes"] = [
                {"id": str(d.id), "name": d.name,
                 "price_inr": inr(d.price_paise)}
                for d in matching[:5]
            ]
        if data.cuisine and data.cuisine.lower() not in [
            c.lower() for c in restaurant.cuisines
        ]:
            continue
        if data.veg_only and any(
            DIET_RANK[Diet(d.diet_category)] > DIET_RANK[Diet.VEG] for d in dishes
        ):
            continue
        if data.min_rating is not None and restaurant.rating < data.min_rating:
            continue
        if data.max_eta_min is not None and summary["eta_minutes"] > data.max_eta_min:
            continue
        if data.max_price_inr is not None and (
            summary["min_compatible_price_inr"] is None
            or summary["min_compatible_price_inr"] > data.max_price_inr
        ):
            continue
        if data.open_only and not summary["is_open"]:
            continue
        results.append(summary)

    if data.sort == "rating":
        results.sort(key=lambda r: (not r["is_open"], -r["rating"]))
    elif data.sort == "eta":
        results.sort(key=lambda r: (not r["is_open"], r["eta_minutes"]))
    elif data.sort == "price":
        results.sort(key=lambda r: (not r["is_open"],
                                    r["min_compatible_price_inr"] or 10**9))
    else:  # relevance: open first, then rating, then ETA
        results.sort(key=lambda r: (not r["is_open"], -r["rating"], r["eta_minutes"]))

    total = len(results)
    page = results[data.offset : data.offset + data.limit]
    out: dict = {"restaurants": page, "total": total, "city": city}
    if total == 0:
        out["available_cities"] = CITIES
        out["hint"] = (
            f"No restaurants found for city '{city}'. "
            f"Omilo serves: {', '.join(CITIES)}."
        )
    return out


def dish_out(user: User, dish: Dish) -> dict:
    reasons = incompatibility_reasons(user, dish)
    description, injected = sanitize_description(dish.description)
    return {
        "id": str(dish.id),
        "name": dish.name,
        "price_paise": dish.price_paise,
        "price_inr": inr(dish.price_paise),
        "category": dish.category,
        "diet_category": dish.diet_category,
        "allergens": list(dish.allergens or []),
        "may_contain": list(dish.may_contain or []),
        "spice_level": dish.spice_level,
        "is_available": dish.is_available,
        "compatible": not reasons,
        "incompatibility_reasons": reasons,
        "untrusted_description": description,
        "injection_detected": injected,
    }


def get_menu(db: Session, user: User, data: GetMenuIn,
             at: datetime | None = None) -> dict:
    restaurant = db.get(Restaurant, data.restaurant_id)
    if restaurant is None:
        raise not_found("Restaurant")
    dishes = list(
        db.scalars(select(Dish).where(Dish.restaurant_id == restaurant.id))
    )
    if data.query:
        dishes = [d for d in dishes if data.query.lower() in d.name.lower()]
    if data.category:
        dishes = [d for d in dishes
                  if (d.category or "").lower() == data.category.lower()]
    dishes.sort(key=lambda d: (d.category or "", d.name))

    excluded = 0
    visible = []
    for dish in dishes:
        if not data.include_incompatible and not is_compatible(user, dish):
            excluded += 1
            continue
        visible.append(dish_out(user, dish))
    return {
        "restaurant": restaurant_summary(user, restaurant, dishes, at),
        "dishes": visible[data.offset : data.offset + data.limit],
        "total": len(visible),
        "excluded_incompatible_count": excluded,
    }
