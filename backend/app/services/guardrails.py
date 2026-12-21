"""Guardrails in code — the heart of M5.

Every door (REST, MCP, Omilo) calls these through the service layer, so a
dish that violates the user's diet or contains their allergen cannot be
added, previewed or ordered no matter what an LLM was talked into.
"""

from __future__ import annotations

from app.errors import AppError
from app.models import DIET_RANK, Diet, Dish, User

CANONICAL_ALLERGENS = [
    "peanut", "tree_nut", "milk", "egg", "soy",
    "wheat", "fish", "shellfish", "sesame", "mustard",
]

ALLERGEN_SYNONYMS = {
    "peanuts": "peanut", "groundnut": "peanut", "groundnuts": "peanut",
    "tree nut": "tree_nut", "tree nuts": "tree_nut", "nuts": "tree_nut",
    "almond": "tree_nut", "cashew": "tree_nut", "walnut": "tree_nut",
    "dairy": "milk", "paneer": "milk", "curd": "milk", "cheese": "milk",
    "butter": "milk", "ghee": "milk", "lactose": "milk",
    "eggs": "egg",
    "soya": "soy",
    "gluten": "wheat", "maida": "wheat", "atta": "wheat",
    "prawn": "shellfish", "prawns": "shellfish", "shrimp": "shellfish",
    "crab": "shellfish",
    "til": "sesame",
    "sarson": "mustard", "rai": "mustard",
}

CITIES = ["Mohali", "Chandigarh", "Ludhiana", "Amritsar", "Jalandhar", "Delhi"]
CITY_ALIASES = {
    "new delhi": "Delhi", "dilli": "Delhi",
    "sas nagar": "Mohali", "sahibzada ajit singh nagar": "Mohali",
    "chd": "Chandigarh",
}


def normalize_allergens(raw: list[str] | None) -> list[str]:
    """Lowercase, map synonyms, dedupe. Unknown allergens are kept as custom
    strings (still matched against dishes) rather than rejected."""
    out: list[str] = []
    for item in raw or []:
        name = str(item).strip().lower().replace("-", "_")
        name = ALLERGEN_SYNONYMS.get(name, ALLERGEN_SYNONYMS.get(name.replace("_", " "), name))
        if name and name not in out:
            out.append(name)
    return out


def normalize_city(raw: str | None) -> str | None:
    if not raw:
        return None
    key = str(raw).strip().lower()
    if key in CITY_ALIASES:
        return CITY_ALIASES[key]
    for city in CITIES:
        if key == city.lower():
            return city
    return str(raw).strip().title()  # unknown city: kept, search hints at options


def incompatibility_reasons(user: User, dish: Dish) -> list[str]:
    """Why this user may not eat this dish. Empty list means compatible."""
    reasons = []
    if DIET_RANK[Diet(dish.diet_category)] > DIET_RANK[Diet(user.diet)]:
        reasons.append(
            f"{dish.name} is {dish.diet_category}; your profile is {user.diet}."
        )
    hits = sorted(set(user.allergens or []) & set(dish.allergens or []))
    if hits:
        reasons.append(f"{dish.name} contains your allergen(s): {', '.join(hits)}.")
    return reasons


def is_compatible(user: User, dish: Dish) -> bool:
    return not incompatibility_reasons(user, dish)


def check_dish(user: User, dish: Dish) -> None:
    """Raise the specific guardrail error, or return None if allowed."""
    if DIET_RANK[Diet(dish.diet_category)] > DIET_RANK[Diet(user.diet)]:
        raise AppError(
            "DIET_VIOLATION",
            f"{dish.name} is {dish.diet_category}; your profile is {user.diet}. "
            "It cannot be added.",
            status=422,
            details={"dish_id": str(dish.id), "dish_diet": dish.diet_category,
                     "user_diet": user.diet},
        )
    hits = sorted(set(user.allergens or []) & set(dish.allergens or []))
    if hits:
        raise AppError(
            "ALLERGEN_BLOCKED",
            f"{dish.name} contains your allergen(s): {', '.join(hits)}. "
            "It cannot be added.",
            status=422,
            details={"dish_id": str(dish.id), "allergens": hits},
        )


def may_contain_warnings(user: User, dishes: list[Dish]) -> list[str]:
    """may_contain warns but does not block (blocking would empty most menus)."""
    warnings = []
    for dish in dishes:
        hits = sorted(set(user.allergens or []) & set(dish.may_contain or []))
        if hits:
            warnings.append(f"{dish.name} may contain: {', '.join(hits)}.")
    return warnings
