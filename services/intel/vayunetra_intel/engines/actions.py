"""Action catalogue (B7): data/actions/actions.json, validated against the Action contract."""
from __future__ import annotations

import json
from functools import lru_cache

from ..config import DATA_DIR
from ..schemas import Action

PATH = DATA_DIR / "actions" / "actions.json"


@lru_cache
def _raw() -> dict:
    return json.loads(PATH.read_text(encoding="utf-8"))


def catalogue() -> list[dict]:
    """Contract-exact Action dicts (validated)."""
    return [Action.model_validate(a).model_dump(mode="json") for a in _raw()["actions"]]


def by_id() -> dict[str, dict]:
    return {a["id"]: a for a in catalogue()}


def planning() -> dict:
    return _raw().get("planning", {})


def active_hours(action_id: str) -> float:
    return float(planning().get("active_hours", {}).get(action_id, 24))
