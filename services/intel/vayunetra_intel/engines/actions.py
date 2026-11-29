"""Action catalogue (B7): data/actions/actions.json, validated against the Action contract."""
from __future__ import annotations

import contextvars
import json
from contextlib import contextmanager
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


_override: "contextvars.ContextVar[dict[str, dict] | None]" = contextvars.ContextVar("actions_override",
                                                                                     default=None)


@contextmanager
def overridden(edits: dict[str, dict] | None):
    """Use edited assumptions ({action_id: {effect_low?, effect_high?, cost_inr?}}) inside the block."""
    token = _override.set(edits or None)
    try:
        yield
    finally:
        _override.reset(token)


def by_id() -> dict[str, dict]:
    edits = _override.get()
    if edits:
        base = {a["id"]: a for a in catalogue()}
        return {k: ({**v, **edits[k]} if k in edits else v) for k, v in base.items()}
    return {a["id"]: a for a in catalogue()}


def planning() -> dict:
    return _raw().get("planning", {})


def active_hours(action_id: str) -> float:
    return float(planning().get("active_hours", {}).get(action_id, 24))
