"""Stub flow end to end: inject event → incident → SSE steps → awaiting_approval → approve → report + alerts."""
import asyncio
import json

from vayunetra_intel import on_pollution_event
from vayunetra_intel import schemas as S
from vayunetra_intel.api import intel_events
from vayunetra_intel.config import FIXTURES_DIR
from vayunetra_intel.sse import Broadcaster, format_event


def _sse_data(text: str) -> list[dict]:
    out = []
    for block in text.split("\n\n"):
        lines = [ln[6:] for ln in block.split("\n") if ln.startswith("data: ")]
        if lines:
            out.append(json.loads("\n".join(lines)))
    return out


def test_inject_event_runs_to_awaiting_approval_and_streams_steps(client):
    inc = client.post("/api/intel/dev/inject-event").json()
    assert inc["status"] == "awaiting_approval" and inc["is_replay"] is True     # RUN_INLINE=true in tests
    inv_id = inc["investigation_id"]
    with client.stream("GET", f"/api/investigations/{inv_id}/stream?follow=false") as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        body = "".join(r.iter_text())
    assert body.startswith(": heartbeat")
    steps = [S.AgentStep.model_validate(s) for s in _sse_data(body)]
    assert [s.seq for s in steps] == list(range(1, len(steps) + 1))
    assert steps[-1].kind == "awaiting_approval"
    assert "id: 1\n" in body
    with client.stream("GET", f"/api/investigations/{inv_id}/stream?follow=false",
                       headers={"Last-Event-ID": str(len(steps) - 2)}) as r:
        assert [s["seq"] for s in _sse_data("".join(r.iter_text()))] == [len(steps) - 1, len(steps)]
    inv = client.get(f"/api/investigations/{inv_id}").json()
    assert inv["incident_id"] == inc["id"] and inv["hypotheses"][0]["rank"] == 1


def test_fixture_incident_approve_assign_close(client):
    inv = client.get("/api/investigations/inv_diwali_kkp").json()
    pf_ids = [p["id"] for p in inv["portfolios"]]
    done = client.post("/api/incidents/inc_diwali_kkp/approve", json={"portfolio_id": pf_ids[0], "note": "ok"}).json()
    S.Investigation.model_validate(done)
    assert done["status"] == "finished" and done["steps"][-1]["kind"] == "run_finished"
    assert set(done["report"]["alerts"]) == {"en", "hi", "te"} and done["report"]["citations"]
    assert client.get("/api/incidents/inc_diwali_kkp").json()["status"] == "action_assigned"
    alerts = client.get("/api/alerts?ward_id=kukatpally&audience=citizen").json()
    assert any(a.get("incident_id") == "inc_diwali_kkp" and a["created_at"] > "2026" for a in alerts)
    asg = client.post("/api/incidents/inc_diwali_kkp/assign", json={"portfolio_id": pf_ids[1]}).json()
    assert len(asg) == len(inv["portfolios"][1]["actions"])
    assert client.post("/api/incidents/inc_diwali_kkp/close").json()["status"] == "closed"


def test_approve_rules(client):
    r = client.post("/api/incidents/inc_bhogi_mkg/approve", json={"portfolio_id": "x"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_awaiting_approval"
    r = client.post("/api/incidents/inc_diwali_kkp/approve", json={"portfolio_id": "nope"})
    assert r.status_code == 404


def test_same_ward_pollutant_within_3h_is_deduplicated(client):
    first = client.post("/api/intel/dev/inject-event").json()
    base = json.loads(json.dumps(first))
    event = {"id": "evt_again", "ward_id": base["ward_id"], "lat": base["lat"], "lng": base["lng"],
             "pollutant": "pm25", "value": base["peak_value"] + 20, "baseline": 61, "z": 7.2,
             "detected_at": base["detected_at"], "station_ids": ["ls_kukatpally_01"], "severity": "critical",
             "is_replay": True}
    second = client.post("/api/intel/dev/inject-event", json=event).json()
    assert second["id"] == first["id"] and second["peak_value"] == base["peak_value"] + 20
    other = client.post("/api/intel/dev/inject-event", json={**event, "id": "evt_no2", "pollutant": "no2"}).json()
    assert other["id"] != first["id"]


def test_live_event_never_merges_into_a_fixture_incident(client):
    """Regression (B-P3): the Diwali event at the fixture's own time must start a live investigation."""
    ev = json.loads((FIXTURES_DIR / "api" / "pollution_event.json").read_text(encoding="utf-8"))
    inc = on_pollution_event({**ev, "id": "evt_diwali_live"})
    assert inc.id != "inc_diwali_kkp" and inc.investigation_id in __import__(
        "vayunetra_intel.agents.runs", fromlist=["RUNS"]).RUNS


def test_on_pollution_event_accepts_dicts_and_models(client):
    ev = json.loads((FIXTURES_DIR / "api" / "pollution_event.json").read_text(encoding="utf-8"))
    ev.update(id="evt_dict", ward_id="uppal", detected_at="2026-01-01T00:00:00Z")
    inc = on_pollution_event(ev)
    assert isinstance(inc, S.Incident) and inc.ward_id == "uppal"
    again = on_pollution_event(S.PollutionEvent.model_validate({**ev, "id": "evt_model"}))
    assert again.id == inc.id


def test_dismiss_and_close_rules(client):
    inc = client.post("/api/intel/dev/inject-event").json()
    d = client.post(f"/api/incidents/{inc['id']}/dismiss", json={"reason": "sensor fault"}).json()
    assert d["status"] == "dismissed" and "sensor fault" in d["summary"]
    assert client.post(f"/api/incidents/{inc['id']}/close").status_code == 409
    assert client.post("/api/incidents/inc_bhogi_mkg/dismiss", json={"reason": "x"}).status_code == 409


def test_optimise_infeasible_budget(client):
    r = client.post("/api/mitigation/optimise", json={"incident_id": "inc_diwali_kkp", "budget_inr": 1000,
                                                      "max_lead_time_h": 6, "objective": "reduction"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "infeasible"


def test_verification_missing_is_404(client):
    r = client.get("/api/verification/inc_diwali_kkp")
    assert r.status_code == 404 and r.json()["error"]["code"] == "no_verification"


def test_create_alert_requires_authority_and_translates(client):
    body = {"ward_id": "kukatpally", "kind": "naqi", "severity": "warning",
            "message_en": "Air quality is poor. Limit outdoor activity."}
    assert client.post("/api/alerts", json=body).status_code == 403
    r = client.post("/api/alerts", json=body, headers={"X-VayuNetra-Role": "authority"})
    assert r.status_code == 201
    a = S.Alert.model_validate(r.json())
    assert a.message.en == body["message_en"] and a.message.te.startswith("గాలి నాణ్యత")


def _jpeg():
    import io
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (8, 8), (120, 120, 120)).save(b, "JPEG")
    return b.getvalue()


def test_reports_need_consent_and_link_to_open_incident(client, tmp_path, monkeypatch):
    from vayunetra_intel import reports
    monkeypatch.setattr(reports, "UPLOAD_DIR", tmp_path)
    form = {"kind": "smoke", "lat": "17.4851", "lng": "78.4140", "lang": "te", "text": "పొగ"}
    r = client.post("/api/reports", data=form)
    assert r.status_code == 422 and r.json()["error"]["code"] == "consent_required"
    r = client.post("/api/reports", data={**form, "consent": "true"},
                    files={"photo": ("p.jpg", _jpeg(), "image/jpeg")})
    rep = r.json()
    assert r.status_code == 201 and rep["status"] == "linked" and rep["incident_id"] == "inc_diwali_kkp"
    assert client.get(f"/api/reports?ids={rep['id']}").json()[0]["id"] == rep["id"]
    far = client.post("/api/reports", data={**form, "lat": "17.30", "lng": "78.30", "consent": "true"}).json()
    assert far["status"] == "received" and "incident_id" not in far


def test_assistant_streams_deltas_then_done(client):
    with client.stream("POST", "/api/assistant/ask",
                       json={"question": "Why did the air get worse in Kukatpally?", "lang": "te"}) as r:
        msgs = _sse_data("".join(r.iter_text()))
    assert all("delta" in m for m in msgs[:-1]) and msgs[-1]["done"] is True
    assert msgs[-1]["citations"] and msgs[-1]["tools_used"]
    assert "కూకట్‌పల్లి" in "".join(m["delta"] for m in msgs[:-1])


def test_intel_stream_events_are_named_and_typed():
    async def scenario():
        bus = Broadcaster()
        q = bus.subscribe()
        inc = json.loads((FIXTURES_DIR / "api" / "incidents.json").read_text(encoding="utf-8"))[0]
        bus.publish("incident_opened", inc)
        chunks = [c async for c in intel_events(q, heartbeat_s=5, limit=1)]
        return chunks
    chunks = asyncio.run(scenario())
    assert chunks[0] == ": heartbeat\n\n"
    assert chunks[1].startswith("event: incident_opened\ndata: {")
    S.Incident.model_validate(json.loads(chunks[1].split("data: ", 1)[1]))


def test_sse_format_multiline_and_id():
    assert format_event("a\nb", event="x", id=3) == "id: 3\nevent: x\ndata: a\ndata: b\n\n"


def test_dev_health(client):
    h = client.get("/api/health").json()
    assert h["ok"] and h["ports_mode"] == "stub" and len(h["port_functions"]) == 13


def test_cors_allows_both_vite_apps(client):
    for origin in ("http://localhost:5173", "http://localhost:5174"):
        r = client.options("/api/incidents", headers={"Origin": origin, "Access-Control-Request-Method": "GET"})
        assert r.headers.get("access-control-allow-origin") == origin
