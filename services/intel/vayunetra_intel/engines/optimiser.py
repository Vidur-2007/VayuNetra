"""Budget optimiser (B9): PuLP mixed-integer program over the action catalogue, always with a greedy comparison.

Variables   x_a ∈ {0,1} per action;  y_c ≥ 0 = PM2.5 removed from source c (µg/m³, mid estimate)
Objective   reduction:           max Σ_c y_c
            protected_exposure:  max E · (Σ_c y_c + Σ_a w_a · B · x_a)
                                 E = 1 + 0.1 × sensitive sites (schools, hospitals) near the incident;
                                 w_a = exposure weight of advisories (catalogue planning section)
Constraints y_c ≤ Σ_a g_ac · x_a     (g_ac = B · mid contribution_c · mid effect_a, linear per action)
            y_c ≤ B · mid contribution_c   (can't remove more than the source's share → no double counting)
            Σ cost_a x_a ≤ budget;  x_a = 0 if lead_time_a > max_lead_time;
            Σ_{a ∈ dept} x_a ≤ capacity_dept;  Σ_{a ∈ group} x_a ≤ 1 per exclusive group
The chosen set is re-scored with the exact interval scenario engine (B8); the LP is only the selector.
"""
from __future__ import annotations

import logging

from . import actions as catalogue
from . import mitigation as M

log = logging.getLogger("vayunetra.intel.optimiser")
SENSITIVE_WEIGHT = 0.1


def _mid(h: dict) -> float:
    return (h["contribution_low"] + h["contribution_high"]) / 200


def exposure_factor(n_sensitive: int) -> float:
    return 1 + SENSITIVE_WEIGHT * max(0, n_sensitive)


def feasible(action_ids: list[str], max_lead_h: float, acts: dict | None = None) -> bool:
    acts = acts or catalogue.by_id()
    plan = catalogue.planning()
    if any(acts[a]["lead_time_h"] > max_lead_h for a in action_ids):
        return False
    if any(sum(a in grp for a in action_ids) > 1 for grp in plan.get("exclusive_groups", [])):
        return False
    return all(sum(acts[a]["department"] == d for a in action_ids) <= n
               for d, n in plan.get("department_capacity", {}).items())


def objective_value(action_ids: list[str], baseline: float, hyps: list[dict], objective: str,
                    n_sensitive: int = 0) -> float:
    """Exact (combined-effect) mid value of a set, used for greedy and for the comparison."""
    lo, hi = M.removed_fraction(hyps, M.category_reductions(action_ids))
    red = baseline * (lo + hi) / 2
    if objective == "reduction":
        return red
    w = catalogue.planning().get("exposure_weight", {})
    return exposure_factor(n_sensitive) * (red + sum(w.get(a, 0) * baseline for a in action_ids))


def greedy(baseline: float, hyps: list[dict], budget: float, max_lead_h: float, objective: str = "reduction",
           n_sensitive: int = 0) -> list[str]:
    """Best marginal objective per rupee, repeatedly, while feasible; then cheap advisories with leftover money."""
    acts = catalogue.by_id()
    chosen: list[str] = []
    spent = 0.0
    while True:
        base = objective_value(chosen, baseline, hyps, objective, n_sensitive)
        best, best_ratio = None, 0.0
        for aid, a in acts.items():
            if aid in chosen or spent + a["cost_inr"] > budget or not feasible(chosen + [aid], max_lead_h, acts):
                continue
            gain = objective_value(chosen + [aid], baseline, hyps, objective, n_sensitive) - base
            if gain > 1e-9 and gain / a["cost_inr"] > best_ratio:
                best, best_ratio = aid, gain / a["cost_inr"]
        if best is None:
            break
        chosen.append(best)
        spent += acts[best]["cost_inr"]
    for aid, a in sorted(acts.items(), key=lambda kv: kv[1]["cost_inr"]):
        if aid not in chosen and not a["targets"] and spent + a["cost_inr"] <= budget \
                and feasible(chosen + [aid], max_lead_h, acts):
            chosen.append(aid)
            spent += a["cost_inr"]
    return chosen


def solve_lp(baseline: float, hyps: list[dict], budget: float, max_lead_h: float, objective: str = "reduction",
             n_sensitive: int = 0, time_limit_s: int = 10) -> list[str] | None:
    """PuLP/CBC selection. None when the solver is unavailable or fails (caller falls back to greedy)."""
    try:
        import pulp
    except ImportError:
        return None
    acts = catalogue.by_id()
    plan = catalogue.planning()
    share = {h["source"]: _mid(h) for h in hyps}
    prob = pulp.LpProblem("vayunetra_portfolio", pulp.LpMaximize)
    x = {a: pulp.LpVariable(f"x_{i}", cat="Binary") for i, a in enumerate(acts)}
    y = {c: pulp.LpVariable(f"y_{j}", lowBound=0) for j, c in enumerate(share)}
    for c, yc in y.items():
        prob += yc <= pulp.lpSum(baseline * share[c] * (acts[a]["effect_low"] + acts[a]["effect_high"]) / 2 * x[a]
                                 for a in acts if c in acts[a]["targets"])
        prob += yc <= baseline * share[c]
    reduction = pulp.lpSum(y.values())
    if objective == "reduction":
        # tiny tie-breaker: keep advisories when money is left (they cost little and protect exposure)
        prob += reduction + 1e-6 * pulp.lpSum(x[a] for a in acts if not acts[a]["targets"])
    else:
        w = plan.get("exposure_weight", {})
        prob += exposure_factor(n_sensitive) * (reduction + pulp.lpSum(w.get(a, 0) * baseline * x[a] for a in acts))
    prob += pulp.lpSum(acts[a]["cost_inr"] * x[a] for a in acts) <= budget
    for a in acts:
        if acts[a]["lead_time_h"] > max_lead_h:
            prob += x[a] == 0
    for dept, cap in plan.get("department_capacity", {}).items():
        prob += pulp.lpSum(x[a] for a in acts if acts[a]["department"] == dept) <= cap
    for grp in plan.get("exclusive_groups", []):
        prob += pulp.lpSum(x[a] for a in grp if a in x) <= 1
    try:
        status = prob.solve(pulp.PULP_CBC_CMD(msg=False, timeLimit=time_limit_s))
    except Exception as e:          # noqa: BLE001 — solver binary missing or crashed
        log.warning("LP solver failed (%s); using greedy", type(e).__name__)
        return None
    if pulp.LpStatus[status] != "Optimal":
        return None
    return [a for a in acts if (x[a].value() or 0) > 0.5]


def optimise(baseline: float, hyps: list[dict], forecast_points: list[dict], budget: float, max_lead_h: float,
             objective: str = "reduction", n_sensitive: int = 0, other_subindices: dict | None = None) -> dict | None:
    """Portfolio fields (without id/incident): LP selection + exact scenario + greedy comparison."""
    lp = solve_lp(baseline, hyps, budget, max_lead_h, objective, n_sensitive)
    gr = greedy(baseline, hyps, budget, max_lead_h, objective, n_sensitive)
    chosen, method = (lp, "lp") if lp is not None else (gr, "greedy")
    if not chosen:
        return None
    acts = catalogue.by_id()
    sc = M.scenario(baseline, hyps, forecast_points, action_ids=chosen, other_subindices=other_subindices)
    lo, hi = M.removed_fraction(hyps, M.category_reductions(gr))
    return {"budget_inr": float(budget), "objective": objective, "actions": chosen,
            "total_cost_inr": float(sum(acts[a]["cost_inr"] for a in chosen)), "scenario": sc, "method": method,
            "greedy_comparison": {"actions": gr, "reduction_mid": round(baseline * (lo + hi) / 2, 1)},
            "_objective_value": {"lp": round(objective_value(chosen, baseline, hyps, objective, n_sensitive), 2),
                                 "greedy": round(objective_value(gr, baseline, hyps, objective, n_sensitive), 2)}}
