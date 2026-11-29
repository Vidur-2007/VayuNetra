"""Additive endpoints requested by Part C (docs/contract-notes/C.md): assignments, reports by incident, reopen,
optimise with edited assumptions."""
from vayunetra_intel import schemas as S
from vayunetra_intel.engines import actions as catalogue


def test_incident_assignments(client):
    assert client.get("/api/incidents/inc_diwali_kkp/assignments").json() == []
    client.post("/api/incidents/inc_diwali_kkp/assign", json={"portfolio_id": "pf_diwali_300k"})
    rows = client.get("/api/incidents/inc_diwali_kkp/assignments").json()
    assert rows and [r["deadline"] for r in rows] == sorted(r["deadline"] for r in rows)
    for r in rows:
        S.Assignment.model_validate(r)
    assert client.get("/api/incidents/nope/assignments").status_code == 404


def test_reports_by_incident(client):
    rows = client.get("/api/reports?incident_id=inc_diwali_kkp").json()
    assert {r["id"] for r in rows} == {"rpt_kkp_001", "rpt_kkp_002"}           # linked + its duplicate
    assert client.get("/api/reports?incident_id=inc_bhogi_mkg").json() == []


def test_reopen(client):
    assert client.post("/api/incidents/inc_diwali_kkp/reopen").status_code == 409     # still open
    assert client.post("/api/incidents/inc_bhogi_mkg/reopen").json()["status"] == "verifying"   # has a verification
    d = client.post("/api/incidents/inc_fault_snt/reopen").json()
    assert d["status"] == "detected" and not d.get("summary", "").startswith("Dismissed")
    client.post("/api/incidents/inc_diwali_kkp/assign", json={"portfolio_id": "pf_diwali_300k"})
    client.post("/api/incidents/inc_diwali_kkp/close")
    assert client.post("/api/incidents/inc_diwali_kkp/reopen").json()["status"] == "action_assigned"


def test_optimise_with_edited_assumptions(client):
    body = {"incident_id": "inc_diwali_kkp", "budget_inr": 300000, "max_lead_time_h": 6, "objective": "reduction"}
    base = client.post("/api/mitigation/optimise", json=body).json()
    edited = client.post("/api/mitigation/optimise", json={**body, "actions_override": [
        {"id": "act_traffic_diversion", "effect_low": 0.6, "effect_high": 0.8, "cost_inr": 20000}]}).json()
    S.Portfolio.model_validate(edited)
    assert edited["id"].endswith("_edited") and "act_traffic_diversion" in edited["actions"]
    assert any("Edited assumptions" in a for a in edited["scenario"]["assumptions"])
    assert edited["scenario"]["immediate"]["high"] > base["scenario"]["immediate"]["high"]
    assert catalogue.by_id()["act_traffic_diversion"]["cost_inr"] == 150000       # catalogue itself unchanged
    bad = client.post("/api/mitigation/optimise", json={**body, "actions_override": [
        {"id": "act_traffic_diversion", "effect_low": 0.9, "effect_high": 0.1}]})
    assert bad.status_code == 422
    assert client.post("/api/mitigation/optimise", json={**body, "actions_override": [{"id": "x"}]}).status_code == 422
