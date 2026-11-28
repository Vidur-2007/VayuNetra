"""mitigation_agent planning hook. B4: no scenario engine yet → no portfolios. B8/B9 fill this in."""
from __future__ import annotations

from typing import Callable


def plan_portfolios(state, tool: Callable) -> list[dict]:
    return []
