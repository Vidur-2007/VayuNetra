"""Contract: every fixture matches master §7 exactly, and every §8.2 endpoint exists and returns contract JSON."""
import json

import pytest

from vayunetra_intel import schemas as S
from vayunetra_intel.api import router
from vayunetra_intel.config import FIXTURES_DIR

# master §8.2, verbatim (method, path)
SPEC_8_2 = {
    ("GET", "/api/incidents"), ("GET", "/api/incidents/{incident_id}"),
    ("POST", "/api/incidents/{incident_id}/investigate"), ("POST", "/api/incidents/{incident_id}/approve"),
    ("POST", "/api/incidents/{incident_id}/dismiss"), ("POST", "/api/incidents/{incident_id}/assign"),
    ("POST", "/api/incidents/{incident_id}/close"), ("GET", "/api/investigations/{investigation_id}"),
    ("GET", "/api/investigations/{investigation_id}/stream"), ("GET", "/api/mitigation/actions"),
    ("POST", "/api/mitigation/simulate"), ("POST", "/api/mitigation/optimise"),
    ("GET", "/api/verification/{incident_id}"), ("GET", "/api/alerts"), ("POST", "/api/alerts"),
    ("POST", "/api/push/subscribe"), ("POST", "/api/reports"), ("GET", "/api/reports"),
    ("POST", "/api/assistant/ask"), ("GET", "/api/brief/today"), ("GET", "/api/intel/metrics"),
    ("GET", "/api/intel/stream"), ("POST", "/api/intel/dev/inject-event"),
}
ADDITIVE = {("GET", "/api/push/vapid-public-key"), ("GET", "/api/reports/{report_id}/photo"),
            ("GET", "/api/incidents/{incident_id}/assignments"), ("POST", "/api/incidents/{incident_id}/reopen")}          # logged in docs/contract-notes/B.md

API_FIXTURES = {
    "incidents": (S.Incident, True), "investigations": (S.Investigation, True), "actions": (S.Action, True),
    "scenario": (S.ScenarioResult, False), "assignments": (S.Assignment, True),
    "verifications": (S.Verification, True), "alerts": (S.Alert, True), "citizen_reports": (S.CitizenReport, True),
    "brief": (S.Report, False), "intel_metrics": (S.ModelMetric, True), "pollution_event": (S.PollutionEvent, False),
    "report_template": (S.Report, False), "reporter_steps": (S.AgentStep, True),
}
PORT_FIXTURES = {
    "readings_near": (S.Reading, True), "series": (S.Reading, True), "wind_history": (S.Weather, True),
    "weather_at": (S.Weather, False), "fires_near": (S.Fire, True), "forecast": (S.Forecast, False),
    "hotspots": (S.Hotspot, True), "features_near": (S.FeatureCollection, False), "stations": (S.Station, True),
}


def _load(group, name):
    return json.loads((FIXTURES_DIR / group / f"{name}.json").read_text(encoding="utf-8"))


def test_router_covers_exactly_master_8_2():
    routes = {(m, r.path) for r in router.routes for m in r.methods}
    assert routes == SPEC_8_2 | ADDITIVE


@pytest.mark.parametrize("name", sorted(API_FIXTURES))
def test_api_fixture_matches_contract(name):
    model, many = API_FIXTURES[name]
    data = _load("api", name)
    for item in (data if many else [data]):
        model.model_validate(item)


@pytest.mark.parametrize("name", sorted(PORT_FIXTURES))
def test_port_fixture_matches_contract(name):
    model, many = PORT_FIXTURES[name]
    data = _load("ports", name)
    for item in (data if many else [data]):
        model.model_validate(item)


@pytest.mark.parametrize("name,model", [("naqi_now", S.Naqi), ("episode", S.Episode)])
def test_keyed_port_fixtures(name, model):
    for v in _load("ports", name).values():
        model.model_validate(v)


def test_keyed_series_fixtures():
    for rows in _load("ports", "ward_series").values():
        for r in rows:
            S.Reading.model_validate(r)
    for pts in _load("ports", "weather_normalised").values():
        for p in pts:
            S.ForecastPoint.model_validate(p)


def test_assistant_fixture_has_all_languages():
    data = _load("api", "assistant")
    assert set(data) == {"en", "hi", "te"}
    for v in data.values():
        assert v["answer"] and isinstance(v["citations"], list) and isinstance(v["tools_used"], list)


def test_hypothesis_evidence_ids_resolve():
    for inv in _load("api", "investigations"):
        ids = {e["id"] for e in inv["evidence"]}
        for h in inv["hypotheses"]:
            assert set(h["evidence_for"]) | set(h["evidence_against"]) <= ids, h["source"]


def test_fixture_values_are_labelled_as_replay_or_simulated():
    """Principle 2: nothing in the fixtures may look like live observed data."""
    for r in _load("ports", "series"):
        assert r["provenance"]["origin"] == "replay"
        assert r["provenance"]["is_simulated"] == r["station_id"].startswith("ls_")
    for inc in _load("api", "incidents"):
        assert inc["is_replay"] is True


def test_models_forbid_unknown_fields():
    with pytest.raises(Exception):
        S.Alert.model_validate({**_load("api", "alerts")[0], "surprise": 1})


def test_optional_fields_are_omitted_not_null():
    inc = S.Incident.model_validate({**_load("api", "incidents")[0], "summary": None})
    assert "summary" not in S.dump(inc)


# ---------- every endpoint answers with contract JSON
def _check(resp, model, many=False, status=200):
    assert resp.status_code == status, resp.text
    body = resp.json()
    for item in (body if many else [body]):
        model.model_validate(item)
    return body


def test_get_endpoints_return_contract_json(client):
    _check(client.get("/api/incidents"), S.Incident, many=True)
    _check(client.get("/api/incidents?status=closed"), S.Incident, many=True)
    detail = _check(client.get("/api/incidents/inc_diwali_kkp"), S.IncidentDetail)
    assert detail["investigation"]["status"] == "awaiting_approval"
    _check(client.get("/api/investigations/inv_diwali_kkp"), S.Investigation)
    _check(client.get("/api/mitigation/actions"), S.Action, many=True)
    _check(client.get("/api/verification/inc_bhogi_mkg"), S.Verification)
    _check(client.get("/api/alerts?ward_id=kukatpally&audience=citizen"), S.Alert, many=True)
    _check(client.get("/api/reports?ids=rpt_kkp_001,rpt_kkp_002"), S.CitizenReport, many=True)
    _check(client.get("/api/brief/today"), S.Report)
    _check(client.get("/api/intel/metrics"), S.ModelMetric, many=True)


def test_post_endpoints_return_contract_json(client):
    _check(client.post("/api/mitigation/simulate", json={"incident_id": "inc_diwali_kkp",
                                                          "reductions": {"traffic": 0.2, "other": 0.1}}),
           S.ScenarioResult)
    pf = _check(client.post("/api/mitigation/optimise", json={"incident_id": "inc_diwali_kkp", "budget_inr": 400000,
                                                               "max_lead_time_h": 6, "objective": "reduction"}),
                S.Portfolio)
    assert pf["total_cost_inr"] <= 400000
    _check(client.post("/api/incidents/inc_diwali_kkp/assign", json={"portfolio_id": "pf_diwali_300k"}),
           S.Assignment, many=True)
    r = client.post("/api/incidents/inc_fault_snt/investigate")
    assert r.status_code == 200 and r.json()["investigation_id"].startswith("inv_")
    _check(client.post("/api/incidents/inc_diwali_kkp/close"), S.Incident)
    _check(client.post("/api/intel/dev/inject-event"), S.Incident)
    _check(client.post("/api/reports", data={"kind": "smoke", "lat": "17.487", "lng": "78.41", "lang": "te",
                                             "consent": "true"}), S.CitizenReport, status=201)
    assert client.post("/api/push/subscribe", json={"endpoint": "https://push.example/abc",
                                                    "keys": {"p256dh": "x", "auth": "y"}}).status_code == 204


def test_errors_use_api_error_envelope(client):
    for resp in (client.get("/api/incidents/nope"), client.get("/api/investigations/nope"),
                 client.post("/api/mitigation/optimise", json={"incident_id": "inc_diwali_kkp"}),
                 client.post("/api/alerts", json={"ward_id": "kukatpally", "kind": "naqi", "severity": "info",
                                                  "message_en": "x"})):
        assert resp.status_code >= 400
        S.ApiError.model_validate(resp.json())
