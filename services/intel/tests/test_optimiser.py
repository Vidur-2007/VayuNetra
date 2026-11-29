"""B9 optimiser: PuLP/CBC optimality, every constraint, objectives, greedy comparison, solver fallback."""
import itertools

import pytest

from vayunetra_intel import schemas as S
from vayunetra_intel.engines import actions as catalogue
from vayunetra_intel.engines import optimiser as O

HYPS = [{"source": "other", "contribution_low": 45, "contribution_high": 65},
        {"source": "traffic", "contribution_low": 15, "contribution_high": 30},
        {"source": "waste_burning", "contribution_low": 5, "contribution_high": 15},
        {"source": "road_dust", "contribution_low": 0, "contribution_high": 10}]
POINTS = [{"valid_at": f"2026-01-01T{h:02d}:00:00Z", "horizon_h": h, "p10": 150.0, "p50": 190.0, "p90": 240.0}
          for h in range(1, 13)]
B = 196.0


def linear_value(ids):
    acts = catalogue.by_id()
    share = {h["source"]: (h["contribution_low"] + h["contribution_high"]) / 200 for h in HYPS}
    total = 0.0
    for c, sh in share.items():
        g = sum(B * sh * (acts[a]["effect_low"] + acts[a]["effect_high"]) / 2 for a in ids if c in acts[a]["targets"])
        total += min(g, B * sh)
    return total


@pytest.mark.parametrize("budget,lead", [(150000, 6), (300000, 6), (600000, 4), (450000, 2)])
def test_lp_is_optimal_against_brute_force(budget, lead):
    acts = catalogue.by_id()
    chosen = O.solve_lp(B, HYPS, budget, lead)
    assert chosen is not None
    best = 0.0
    ids = list(acts)
    for r in range(len(ids) + 1):
        for combo in itertools.combinations(ids, r):
            if sum(acts[a]["cost_inr"] for a in combo) <= budget and O.feasible(list(combo), lead, acts):
                best = max(best, linear_value(combo))
    assert linear_value(chosen) == pytest.approx(best, abs=1e-6)


def test_two_budgets_give_two_feasible_different_portfolios():
    small = O.optimise(B, HYPS, POINTS, 300000, 6)
    big = O.optimise(B, HYPS, POINTS, 600000, 6)
    assert small["method"] == big["method"] == "lp"
    assert small["actions"] != big["actions"]
    acts = catalogue.by_id()
    for p, budget in ((small, 300000), (big, 600000)):
        assert p["total_cost_inr"] <= budget and O.feasible(p["actions"], 6, acts)
        assert p["greedy_comparison"]["actions"] and p["greedy_comparison"]["reduction_mid"] >= 0
        S.ScenarioResult.model_validate(p["scenario"])
        assert p["_objective_value"]["lp"] >= 0.95 * p["_objective_value"]["greedy"]
    assert big["scenario"]["immediate"]["high"] >= small["scenario"]["immediate"]["high"]


def test_constraints_lead_time_capacity_exclusivity():
    acts = catalogue.by_id()
    plan = catalogue.planning()
    p = O.optimise(B, HYPS, POINTS, 5_000_000, 2)
    assert all(acts[a]["lead_time_h"] <= 2 for a in p["actions"])
    p = O.optimise(B, HYPS, POINTS, 5_000_000, 48)
    for grp in plan["exclusive_groups"]:
        assert sum(a in grp for a in p["actions"]) <= 1
    for dept, cap in plan["department_capacity"].items():
        assert sum(acts[a]["department"] == dept for a in p["actions"]) <= cap
    assert O.optimise(B, HYPS, POINTS, 1000, 6) is None         # nothing affordable


def test_protected_exposure_values_advisories():
    red = O.solve_lp(B, HYPS, 200000, 6, "reduction")
    exp = O.solve_lp(B, HYPS, 200000, 6, "protected_exposure", n_sensitive=3)
    assert {"act_school_advisory", "act_public_advisory"} <= set(exp)
    assert O.objective_value(exp, B, HYPS, "protected_exposure", 3) >= \
        O.objective_value(red, B, HYPS, "protected_exposure", 3) - 1e-9


def test_solver_failure_falls_back_to_greedy(monkeypatch):
    monkeypatch.setattr(O, "solve_lp", lambda *a, **k: None)
    p = O.optimise(B, HYPS, POINTS, 300000, 6)
    assert p["method"] == "greedy" and p["actions"] == p["greedy_comparison"]["actions"]


EVENT = {"id": "evt_b9", "ward_id": "kukatpally", "lat": 17.4849, "lng": 78.4138, "pollutant": "pm25",
         "value": 224.0, "baseline": 61.0, "z": 6.8, "detected_at": "2026-09-01T16:30:00Z",
         "station_ids": ["ls_kukatpally_01", "sanathnagar_tspcb"], "severity": "severe", "is_replay": True}


def test_optimise_endpoint_and_graph_use_the_lp(client):
    inc = client.post("/api/intel/dev/inject-event", json=EVENT).json()
    inv = client.get(f"/api/investigations/{inc['investigation_id']}").json()
    assert inv["portfolios"] and all(p["method"] == "lp" and p["greedy_comparison"] for p in inv["portfolios"])
    a = client.post("/api/mitigation/optimise", json={"incident_id": inc["id"], "budget_inr": 300000,
                                                      "max_lead_time_h": 6, "objective": "reduction"}).json()
    b = client.post("/api/mitigation/optimise", json={"incident_id": inc["id"], "budget_inr": 600000,
                                                      "max_lead_time_h": 6, "objective": "protected_exposure"}).json()
    for p in (a, b):
        S.Portfolio.model_validate(p)
        assert p["method"] == "lp" and "greedy_comparison" in p
    assert a["actions"] != b["actions"] and b["id"].endswith("_px")
