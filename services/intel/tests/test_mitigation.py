"""B8 scenario engine: interval arithmetic, consistent ranges, lead times, NAQI band helper, API + graph wiring."""
import pytest

from vayunetra_intel import schemas as S
from vayunetra_intel.agents.mitigation import DEFAULT_BUDGETS, feasible
from vayunetra_intel.engines import actions as catalogue
from vayunetra_intel.engines import mitigation as M
from vayunetra_intel.store import store

HYPS = [{"source": "traffic", "contribution_low": 30, "contribution_high": 50},
        {"source": "road_dust", "contribution_low": 10, "contribution_high": 20}]
POINTS = [{"valid_at": f"2026-01-01T{h:02d}:00:00Z", "horizon_h": h, "p10": 80.0, "p50": 100.0, "p90": 130.0}
          for h in range(0, 12)]
EVENT = {"id": "evt_b8", "ward_id": "kukatpally", "lat": 17.4849, "lng": 78.4138, "pollutant": "pm25",
         "value": 224.0, "baseline": 61.0, "z": 6.8, "detected_at": "2026-08-01T16:30:00Z",
         "station_ids": ["ls_kukatpally_01", "sanathnagar_tspcb"], "severity": "severe", "is_replay": True}


@pytest.mark.parametrize("c,idx", [(0, 0), (30, 50), (60, 100), (90, 200), (120, 300), (250, 400), (196, 359),
                                   (30.5, 51), (600, 500)])
def test_pm25_subindex_cpcb_breakpoints(c, idx):
    assert M.pm25_subindex(c) == idx


def test_band_edges():
    assert [M.band(v) for v in (50, 51, 100, 101, 200, 201, 300, 301, 400, 401)] == [
        "good", "satisfactory", "satisfactory", "moderate", "moderate", "poor", "poor", "very_poor", "very_poor", "severe"]


def test_interval_arithmetic_is_exact():
    sc = M.scenario(200.0, HYPS, POINTS, reductions={"traffic": 0.2, "road_dust": 0.5})
    # low = 200 × (0.30×0.2 + 0.10×0.5) = 22 ; high = 200 × (0.50×0.2 + 0.20×0.5) = 40
    assert sc["immediate"] == {"low": 22.0, "high": 40.0}
    assert sc["naqi_after"] == {"low": M.pm25_subindex(160), "high": M.pm25_subindex(178)}
    p = sc["forecast_impact"][5]
    assert (p["p10"], p["p50"], p["p90"]) == (round(80 * 0.8, 1), round(100 * (1 - 0.155), 1), round(130 * 0.89, 1))
    assert sc["forecast_impact"][0]["p50"] == 100.0           # reductions start at the first forecast hour


def test_combined_effects_never_exceed_each_part_summed():
    lo, hi = M.combined([(0.2, 0.4), (0.5, 0.5)])
    assert lo == pytest.approx(0.6) and hi == pytest.approx(0.7)
    assert M.removed_fraction([{"source": "traffic", "contribution_low": 90, "contribution_high": 100}],
                              {"traffic": (1.0, 1.0)}) == (0.9, 1.0)


def test_action_lead_times_shape_the_forecast_curve():
    sc = M.scenario(200.0, HYPS, POINTS, action_ids=["act_heavy_vehicle_restriction"])       # lead 4 h, active 6 h
    p50 = [p["p50"] for p in sc["forecast_impact"]]
    assert p50[:4] == [100.0] * 4 and p50[4] < 100.0 and p50[9] < 100.0 and p50[10] == 100.0
    assert sc["per_action"][0]["action_id"] == "act_heavy_vehicle_restriction"


def _consistent(sc, baseline, naqi_now=None):
    S.ScenarioResult.model_validate(sc)
    imm = sc["immediate"]
    assert 0 <= imm["low"] <= imm["high"] <= baseline
    assert sc["naqi_after"]["low"] <= sc["naqi_after"]["high"]
    for p in sc["forecast_impact"]:
        assert p["p10"] <= p["p50"] <= p["p90"]
    for pa in sc["per_action"]:
        assert 0 <= pa["low"] <= pa["high"] <= imm["high"] + 0.1
    if naqi_now is not None:
        assert sc["naqi_after"]["high"] <= naqi_now


@pytest.fixture
def incident(client):
    inc = client.post("/api/intel/dev/inject-event", json=EVENT).json()
    assert inc["status"] == "awaiting_approval"
    return inc


def test_simulate_endpoint_returns_consistent_ranges(client, incident):
    naqi = M.pm25_subindex(incident["peak_value"])
    prev = -1.0
    for r in (0.0, 0.1, 0.3, 0.6, 1.0):                       # monotone in the reduction
        sc = client.post("/api/mitigation/simulate", json={"incident_id": incident["id"],
                                                           "reductions": {"other": r, "traffic": r}}).json()
        _consistent(sc, sc["baseline_pm25"], naqi)
        assert sc["immediate"]["high"] >= prev and sc["per_action"] == []
        prev = sc["immediate"]["high"]
    assert sc["baseline_pm25"] == incident["peak_value"]


def test_simulate_with_actions(client, incident):
    ids = ["act_ban_notice", "act_burning_patrol", "act_traffic_diversion"]
    sc = client.post("/api/mitigation/simulate", json={"incident_id": incident["id"], "action_ids": ids}).json()
    _consistent(sc, sc["baseline_pm25"])
    assert [p["action_id"] for p in sc["per_action"]] == ids
    assert sc["immediate"]["high"] >= max(p["high"] for p in sc["per_action"])
    assert sc["immediate"]["high"] <= sum(p["high"] for p in sc["per_action"]) + 0.2
    assert any("assumption" in a for a in sc["assumptions"])


def test_simulate_validation(client, incident):
    r = client.post("/api/mitigation/simulate", json={"incident_id": incident["id"], "reductions": {"traffic": 20}})
    assert r.status_code == 422
    r = client.post("/api/mitigation/simulate", json={"incident_id": incident["id"], "action_ids": ["nope"]})
    assert r.status_code == 422 and r.json()["error"]["detail"]["unknown"] == ["nope"]
    assert client.post("/api/mitigation/simulate", json={"incident_id": "nope", "reductions": {}}).status_code == 404


def test_graph_run_proposes_feasible_portfolios_and_approval_completes(client, incident):
    inv = store.investigations[incident["investigation_id"]]
    pfs = [S.Portfolio.model_validate(p) for p in inv["portfolios"]]
    acts = catalogue.by_id()
    assert 1 <= len(pfs) <= len(DEFAULT_BUDGETS)
    for p, budget in zip(pfs, DEFAULT_BUDGETS):
        assert p.total_cost_inr <= budget and p.incident_id == incident["id"]
        assert feasible(p.actions, acts, 6.0)
        assert p.total_cost_inr == sum(acts[a]["cost_inr"] for a in p.actions)
        _consistent(p.scenario.model_dump(exclude_none=True), p.scenario.baseline_pm25)
        assert p.scenario.immediate.high > 0
    tools = [s for s in inv["steps"] if s.get("tool") == "optimise"]
    assert len(tools) == 2 * len(DEFAULT_BUDGETS)
    done = client.post(f"/api/incidents/{incident['id']}/approve",
                       json={"portfolio_id": pfs[0].id, "note": "go"}).json()
    S.Investigation.model_validate(done)
    assert done["status"] == "finished" and done["report"]["alerts"]["te"] and done["report"]["citations"]
    assert done["steps"][-1]["kind"] == "run_finished"
    assert client.get(f"/api/incidents/{incident['id']}").json()["status"] == "action_assigned"
    assert {a["action_id"] for a in store.assignments if a["incident_id"] == incident["id"]} == set(pfs[0].actions)


def test_optimise_endpoint_builds_from_the_investigation(client, incident):
    small = client.post("/api/mitigation/optimise", json={"incident_id": incident["id"], "budget_inr": 150000,
                                                          "max_lead_time_h": 6, "objective": "reduction"}).json()
    big = client.post("/api/mitigation/optimise", json={"incident_id": incident["id"], "budget_inr": 900000,
                                                        "max_lead_time_h": 6, "objective": "reduction"}).json()
    for p in (small, big):
        S.Portfolio.model_validate(p)
    assert small["total_cost_inr"] <= 150000 < big["total_cost_inr"] <= 900000
    assert big["scenario"]["immediate"]["high"] >= small["scenario"]["immediate"]["high"]
    r = client.post("/api/mitigation/optimise", json={"incident_id": incident["id"], "budget_inr": 1000,
                                                      "max_lead_time_h": 6, "objective": "reduction"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "infeasible"
