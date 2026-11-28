"""Scenario engine (B8): interval arithmetic over contribution ranges × action effect ranges.

immediate   = Σ_c  [contrib_low_c, contrib_high_c] / 100 × [r_low_c, r_high_c] × baseline PM2.5
              (r_c = combined effect of the actions targeting source c: 1 − Π(1 − e_a), lows with lows, highs with highs;
               or the user's reduction for c on /simulate). The removed share is capped at 100 %.
forecast    = for each forecast point, the actions active at that horizon (lead time ≤ h < lead time + active hours)
              scale p10 by (1 − f_high), p50 by (1 − f_mid), p90 by (1 − f_low)  → the band widens, never inverts.
naqi_after  = CPCB PM2.5 sub-index of (baseline − high) … (baseline − low), max'd with the other pollutants'
              current sub-indices (assumed unchanged).
Every effect is an assumption from the catalogue; the result says so in `assumptions`.
"""
from __future__ import annotations

from typing import Iterable

from . import actions as catalogue

# CPCB NAQI PM2.5 (24 h) breakpoints: (C_low, C_high, I_low, I_high) — same edges as master §11
PM25_BREAKPOINTS = [(0, 30, 0, 50), (31, 60, 51, 100), (61, 90, 101, 200), (91, 120, 201, 300),
                    (121, 250, 301, 400), (251, 500, 401, 500)]
BANDS = [(50, "good"), (100, "satisfactory"), (200, "moderate"), (300, "poor"), (400, "very_poor"), (500, "severe")]


def pm25_subindex(c: float) -> float:
    c = max(0.0, float(c))
    for lo, hi, ilo, ihi in PM25_BREAKPOINTS:
        if c <= hi:
            lo_eff = lo if c >= lo else c          # values between bands (e.g. 30.5) take the next band's start
            return round(ilo + (ihi - ilo) * (c - lo_eff) / (hi - lo), 0) if hi > lo else float(ilo)
    return 500.0


def band(index: float) -> str:
    for edge, name in BANDS:
        if index <= edge:
            return name
    return "severe"


def _r1(x: float) -> float:
    return round(float(x), 1)


def combined(effects: Iterable[tuple[float, float]]) -> tuple[float, float]:
    lo_keep, hi_keep = 1.0, 1.0
    for lo, hi in effects:
        lo_keep *= 1 - lo
        hi_keep *= 1 - hi
    return 1 - lo_keep, 1 - hi_keep


def category_reductions(action_ids: list[str], horizon_h: float | None = None) -> dict[str, tuple[float, float]]:
    """Per source category: combined [low, high] fraction removed by the actions (active at horizon_h if given)."""
    acts = catalogue.by_id()
    per: dict[str, list[tuple[float, float]]] = {}
    for aid in action_ids:
        a = acts[aid]
        if horizon_h is not None:
            start = a["lead_time_h"]
            if not (start <= horizon_h < start + catalogue.active_hours(aid)):
                continue
        for c in a["targets"]:
            per.setdefault(c, []).append((a["effect_low"], a["effect_high"]))
    return {c: combined(v) for c, v in per.items()}


def removed_fraction(hypotheses: list[dict], reductions: dict[str, tuple[float, float]]) -> tuple[float, float]:
    """[low, high] share of baseline PM2.5 removed (capped at 1)."""
    lo = hi = 0.0
    for h in hypotheses:
        r = reductions.get(h["source"])
        if r:
            lo += h["contribution_low"] / 100 * r[0]
            hi += h["contribution_high"] / 100 * r[1]
    hi = min(1.0, hi)
    return min(lo, hi), hi


def scenario(baseline_pm25: float, hypotheses: list[dict], forecast_points: list[dict],
             action_ids: list[str] | None = None, reductions: dict[str, float] | None = None,
             other_subindices: dict[str, float] | None = None) -> dict:
    """ScenarioResult for a set of actions, or for direct per-source reductions (fractions 0–1)."""
    action_ids = list(action_ids or [])
    if action_ids:
        red = category_reductions(action_ids)
    else:
        red = {c: (float(v), float(v)) for c, v in (reductions or {}).items()}
    f_lo, f_hi = removed_fraction(hypotheses, red)
    imm = {"low": _r1(baseline_pm25 * f_lo), "high": _r1(baseline_pm25 * f_hi)}

    per_action = []
    for aid in action_ids:
        lo, hi = removed_fraction(hypotheses, category_reductions([aid]))
        per_action.append({"action_id": aid, "low": _r1(baseline_pm25 * lo), "high": _r1(baseline_pm25 * hi)})

    points = []
    for p in forecast_points:
        h = float(p["horizon_h"])
        if action_ids:
            lo, hi = removed_fraction(hypotheses, category_reductions(action_ids, horizon_h=h))
        else:
            lo, hi = (f_lo, f_hi) if h >= 1 else (0.0, 0.0)
        mid = (lo + hi) / 2
        points.append({"valid_at": p["valid_at"], "horizon_h": p["horizon_h"], "p10": _r1(p["p10"] * (1 - hi)),
                       "p50": _r1(p["p50"] * (1 - mid)), "p90": _r1(p["p90"] * (1 - lo))})

    others = max((v for k, v in (other_subindices or {}).items() if k != "pm25"), default=0.0)
    naqi_lo = max(pm25_subindex(baseline_pm25 - imm["high"]), others)
    naqi_hi = max(pm25_subindex(baseline_pm25 - imm["low"]), others)
    assumptions = [
        "Action effects are planning assumptions from the catalogue (is_assumption = true), not measured results.",
        "Source shares are evidence-weighted contribution ranges from the investigation, not measured apportionment.",
        "Sources without a ranked hypothesis are assumed unaffected.",
        "NAQI after uses the CPCB PM2.5 sub-index on the current concentration; other pollutants are assumed unchanged.",
    ]
    if action_ids:
        assumptions.append("Each action reduces its sources only between its lead time and the end of its active hours.")
    else:
        assumptions.append("Reductions are applied from the first forecast hour onwards.")
    return {"baseline_pm25": _r1(baseline_pm25), "immediate": imm, "forecast_impact": points,
            "naqi_after": {"low": naqi_lo, "high": naqi_hi}, "per_action": per_action, "assumptions": assumptions}
