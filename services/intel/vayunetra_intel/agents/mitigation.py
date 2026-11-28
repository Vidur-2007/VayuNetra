"""mitigation_agent: scenario inputs for an incident and candidate portfolios.

B8: portfolios are built greedily (best expected reduction per rupee, respecting lead time, exclusivity and
department capacity). B9 replaces the selection with the PuLP optimiser and keeps greedy as the comparison.
"""
from __future__ import annotations

from typing import Callable

from .. import ports
from ..engines import actions as catalogue
from ..engines import mitigation as M
from ..engines.readings import pollutant_summary

DEFAULT_BUDGETS = (300000, 600000)
DEFAULT_MAX_LEAD_H = 6.0


def baseline_pm25(incident: dict) -> float:
    """Current PM2.5: the event's own value for PM2.5 events, else the mean latest PM2.5 within 5 km."""
    if incident.get("pollutant") == "pm25":
        return float(incident["peak_value"])
    s = pollutant_summary(ports.readings_near(incident["lat"], incident["lng"], 5, 24)).get("pm25") or {}
    return float(s.get("latest") or 0.0)


def scenario_inputs(incident: dict, investigation: dict | None) -> dict:
    inv = investigation or {}
    hyps = inv.get("hypotheses") or []
    fc = inv.get("forecast")
    if not fc:
        try:
            fc = ports.forecast("ward", incident["ward_id"], "pm25").model_dump(mode="json", exclude_none=True)
        except Exception:          # noqa: BLE001 — scenario still works without a forecast curve
            fc = {"points": []}
    try:
        others = dict(ports.naqi_now(incident["ward_id"]).sub_indices)
    except Exception:              # noqa: BLE001
        others = {}
    return {"baseline": baseline_pm25(incident), "hypotheses": hyps, "points": fc.get("points", []),
            "others": others}


def simulate(incident: dict, investigation: dict | None, action_ids=None, reductions=None) -> dict:
    x = scenario_inputs(incident, investigation)
    return M.scenario(x["baseline"], x["hypotheses"], x["points"], action_ids=action_ids, reductions=reductions,
                      other_subindices=x["others"])


def reduction_mid(x: dict, action_ids: list[str]) -> float:
    lo, hi = M.removed_fraction(x["hypotheses"], M.category_reductions(action_ids))
    return x["baseline"] * (lo + hi) / 2


def feasible(action_ids: list[str], acts: dict, max_lead_h: float) -> bool:
    plan = catalogue.planning()
    if any(acts[a]["lead_time_h"] > max_lead_h for a in action_ids):
        return False
    for grp in plan.get("exclusive_groups", []):
        if sum(a in grp for a in action_ids) > 1:
            return False
    cap = plan.get("department_capacity", {})
    for dept, n in cap.items():
        if sum(acts[a]["department"] == dept for a in action_ids) > n:
            return False
    return True


def greedy(x: dict, budget: float, max_lead_h: float) -> list[str]:
    """Repeatedly add the action with the largest marginal mid reduction per rupee that keeps the plan feasible.
    Advisories (no emission effect) are added last if money is left, for the exposure benefit."""
    acts = catalogue.by_id()
    chosen: list[str] = []
    spent = 0.0
    while True:
        base = reduction_mid(x, chosen)
        best, best_ratio = None, 0.0
        for aid, a in acts.items():
            if aid in chosen or not a["targets"] or spent + a["cost_inr"] > budget:
                continue
            if not feasible(chosen + [aid], acts, max_lead_h):
                continue
            gain = reduction_mid(x, chosen + [aid]) - base
            ratio = gain / a["cost_inr"]
            if gain > 1e-9 and ratio > best_ratio:
                best, best_ratio = aid, ratio
        if best is None:
            break
        chosen.append(best)
        spent += acts[best]["cost_inr"]
    for aid, a in sorted(acts.items(), key=lambda kv: kv[1]["cost_inr"]):
        if not a["targets"] and spent + a["cost_inr"] <= budget and feasible(chosen + [aid], acts, max_lead_h):
            chosen.append(aid)
            spent += a["cost_inr"]
    return chosen


def build_portfolio(incident: dict, investigation: dict | None, budget: float, max_lead_h: float,
                    objective: str = "reduction") -> dict | None:
    x = scenario_inputs(incident, investigation)
    chosen = greedy(x, budget, max_lead_h)
    if not chosen:
        return None
    acts = catalogue.by_id()
    sc = M.scenario(x["baseline"], x["hypotheses"], x["points"], action_ids=chosen, other_subindices=x["others"])
    tag = incident["id"].removeprefix("inc_")
    return {"id": f"pf_{tag}_{int(budget // 1000)}k", "incident_id": incident["id"], "budget_inr": float(budget),
            "objective": objective, "actions": chosen, "total_cost_inr": float(sum(acts[a]["cost_inr"] for a in chosen)),
            "scenario": sc, "method": "greedy"}


def plan_portfolios(state, tool: Callable) -> list[dict]:
    """Two budgets → two candidate portfolios for the approver to compare."""
    inc = state.incident
    inv = {"hypotheses": (state.attribution or {}).get("hypotheses") or [], "forecast": state.forecast}
    out = []
    for b in DEFAULT_BUDGETS:
        pf = build_portfolio(inc, inv, b, DEFAULT_MAX_LEAD_H)
        if pf and all(pf["actions"] != p["actions"] for p in out):
            out.append(pf)
    return out
