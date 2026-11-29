"""B6: persistence round-trip, following a live (background) run over SSE, intel stream events."""
import asyncio
import json

from vayunetra_intel import schemas as S
from vayunetra_intel.agents import runs
from vayunetra_intel.api import intel_events
from vayunetra_intel.config import get_settings
from vayunetra_intel.persist import load_all
from vayunetra_intel.sse import intel_bus
from vayunetra_intel.store import StubStore, store

EVENT = {"id": "evt_b6", "ward_id": "kukatpally", "lat": 17.4849, "lng": 78.4138, "pollutant": "pm25",
         "value": 224.0, "baseline": 61.0, "z": 6.8, "detected_at": "2026-07-01T16:30:00Z",
         "station_ids": ["ls_kukatpally_01", "sanathnagar_tspcb"], "severity": "severe", "is_replay": True}


def _data(text):
    return [json.loads(b.split("data: ", 1)[1]) for b in text.split("\n\n") if "data: " in b]


def test_incident_and_investigation_survive_a_restart(client):
    inc = client.post("/api/intel/dev/inject-event", json=EVENT).json()
    live = store.investigations[inc["investigation_id"]]
    fresh = StubStore()                       # a new process: fixtures only
    assert inc["id"] not in fresh.incidents
    assert load_all(fresh) >= 1
    got_inc = S.Incident.model_validate(fresh.incidents[inc["id"]])
    got_inv = S.Investigation.model_validate(fresh.investigations[inc["investigation_id"]])
    assert got_inc.status == "awaiting_approval" and got_inc.investigation_id == got_inv.id
    assert len(got_inv.steps) == len(live["steps"])
    assert {e.id for e in got_inv.evidence} == {e["id"] for e in live["evidence"]}
    assert [h.model_dump(exclude_none=True) for h in got_inv.hypotheses] == \
        [S.Hypothesis.model_validate(h).model_dump(exclude_none=True) for h in live["hypotheses"]]
    e0 = next(e for e in got_inv.evidence if e.id == "ev_sig_ratio")
    assert e0.provenance.uncertainty.level and e0.provenance.lineage


def test_frontend_can_follow_a_live_run(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "run_inline", False)
    monkeypatch.setattr(s, "agent_step_delay_s", 0.01)
    inc = client.post("/api/intel/dev/inject-event", json={**EVENT, "id": "evt_b6_live",
                                                           "detected_at": "2026-07-02T16:30:00Z"}).json()
    assert inc["status"] in ("investigating", "detected")                    # returned before the run ends
    inv_id = inc["investigation_id"]
    with client.stream("GET", f"/api/investigations/{inv_id}/stream?follow=false") as r:
        steps = _data("".join(r.iter_text()))
    runs.wait(inv_id)
    assert steps and steps[-1]["kind"] == "awaiting_approval"
    assert [st["seq"] for st in steps] == list(range(1, len(steps) + 1))
    assert client.get(f"/api/incidents/{inc['id']}").json()["status"] == "awaiting_approval"


def test_intel_stream_announces_new_and_updated_incidents(client):
    async def scenario():
        q = intel_bus.subscribe()
        try:
            await asyncio.to_thread(client.post, "/api/intel/dev/inject-event",
                                    json={**EVENT, "id": "evt_b6_bus", "detected_at": "2026-07-03T16:30:00Z"})
            chunks = []
            gen = intel_events(q, heartbeat_s=2)
            async for c in gen:
                chunks.append(c)
                if sum(1 for x in chunks if x.startswith("event:")) >= 3:
                    break
            return chunks
        finally:
            intel_bus.unsubscribe(q)

    chunks = asyncio.run(scenario())
    events = [c.split("\n")[0].removeprefix("event: ") for c in chunks if c.startswith("event:")]
    assert events[0] == "incident_opened" and "incident_updated" in events
    last = json.loads([c for c in chunks if c.startswith("event:")][-1].split("data: ", 1)[1])
    S.Incident.model_validate(last)
