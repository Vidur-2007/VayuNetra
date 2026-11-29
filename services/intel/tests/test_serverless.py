"""Serverless mode (Vercel): a new run is only recorded; the first stream request drives it under a lease (others
follow from the database); approvals resume inline; saves notify other instances; alerts and assignments survive a
reload from the database (shared.reload)."""
import json

import pytest

from vayunetra_intel import shared
from vayunetra_intel.config import get_settings


def _steps(text: str) -> list[dict]:
    out = []
    for block in text.split("\n\n"):
        lines = [ln[6:] for ln in block.split("\n") if ln.startswith("data: ")]
        if lines:
            out.append(json.loads("\n".join(lines)))
    return out


@pytest.fixture
def serverless(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "serverless", True)
    monkeypatch.setattr(s, "run_inline", False)
    monkeypatch.setattr(s, "sse_max_s", 1.5)
    state = {"changed": 0, "leases": {}}

    def acquire(name, holder, timeout_s):
        if state["leases"].get(name) not in (None, holder):
            return False
        state["leases"][name] = holder
        return True

    def release(name, holder):
        if state["leases"].get(name) == holder:
            del state["leases"][name]

    def changed():
        state["changed"] += 1

    shared.install(on_change=changed, acquire=acquire, renew=lambda n, h: None, release=release)
    yield state
    shared.install()


def test_new_run_waits_for_a_driver_then_the_stream_drives_it(client, serverless):
    inc = client.post("/api/intel/dev/inject-event").json()
    assert inc["status"] == "investigating"                       # recorded, not run: no thread outlives a request
    inv_id = inc["investigation_id"]
    assert client.get(f"/api/investigations/{inv_id}").json()["steps"] == []
    assert serverless["changed"] > 0                              # other instances are told to reload
    with client.stream("GET", f"/api/investigations/{inv_id}/stream?follow=false") as r:
        steps = _steps("".join(r.iter_text()))
    assert [x["seq"] for x in steps] == list(range(1, len(steps) + 1))
    assert steps[-1]["kind"] == "awaiting_approval"
    assert client.get(f"/api/incidents/{inc['id']}").json()["status"] == "awaiting_approval"
    assert serverless["leases"] == {}                             # lease released when the run paused


def test_a_held_lease_means_follow_from_the_database_and_cron_drives_later(client, serverless):
    from vayunetra_intel.agents import runs
    inc = client.post("/api/intel/dev/inject-event").json()
    inv_id = inc["investigation_id"]
    serverless["leases"][f"inv:{inv_id}"] = "someone-else"
    with client.stream("GET", f"/api/investigations/{inv_id}/stream?follow=false") as r:
        assert _steps("".join(r.iter_text())) == []              # followed agent_steps: nothing yet; ended at SSE_MAX_S
    assert inv_id in runs.pending()
    del serverless["leases"][f"inv:{inv_id}"]                     # the other driver went away
    assert runs.drive(inv_id) is True                             # what the ingestion cron does
    assert client.get(f"/api/investigations/{inv_id}").json()["status"] == "awaiting_approval"
    assert runs.drive(inv_id) is False                            # no longer running


def test_approval_resumes_inline_and_alerts_and_assignments_reload_from_the_database(client, serverless):
    from vayunetra_intel.agents import runs
    from vayunetra_intel.store import store
    inc = client.post("/api/intel/dev/inject-event").json()
    inv_id = inc["investigation_id"]
    assert runs.drive(inv_id)
    inv = client.get(f"/api/investigations/{inv_id}").json()
    pf = inv["portfolios"][0]["id"]
    done = client.post(f"/api/incidents/{inc['id']}/approve", json={"portfolio_id": pf, "note": "go"})
    assert done.status_code == 200, done.text
    assert client.get(f"/api/investigations/{inv_id}").json()["status"] == "finished"
    alerts = [a for a in store.alerts if a.get("incident_id") == inc["id"]]
    assignments = [a for a in store.assignments if a["incident_id"] == inc["id"]]
    assert alerts and assignments
    # another instance: rebuilt from the database only
    shared.reload(store)
    assert {a["id"] for a in alerts} <= {a["id"] for a in store.alerts}
    assert {a["id"] for a in assignments} == {a["id"] for a in store.assignments if a["incident_id"] == inc["id"]}
    assert store.incidents[inc["id"]]["status"] == "action_assigned"


def test_reload_publishes_changes_and_keeps_runs_this_process_drives(client, serverless):
    from vayunetra_intel import persist
    from vayunetra_intel.agents import runs
    from vayunetra_intel.sse import intel_bus
    from vayunetra_intel.store import store
    inc = client.post("/api/intel/dev/inject-event").json()
    inv_id = inc["investigation_id"]
    live_copy = store.investigations[inv_id]
    runs._driving.add(inv_id)                                     # pretend this process is mid-run
    try:
        changed = dict(store.incidents[inc["id"]], status="dismissed", summary="closed elsewhere")
        persist.save_incident(changed)                            # written by "another instance"
        seen = []
        intel_bus.publish = lambda event, data: seen.append((event, data["id"], data.get("status")))  # type: ignore
        try:
            stats = shared.reload(store)
        finally:
            del intel_bus.publish
        assert ("incident_updated", inc["id"], "dismissed") in seen and stats["incidents_updated"] >= 1
        assert store.investigations[inv_id] is live_copy          # the in-flight copy survives the reload
    finally:
        runs._driving.discard(inv_id)


def test_steps_after_reads_the_database(client, serverless):
    from vayunetra_intel import persist
    from vayunetra_intel.agents import runs
    inc = client.post("/api/intel/dev/inject-event").json()
    inv_id = inc["investigation_id"]
    runs.drive(inv_id)
    steps, status = persist.steps_after(inv_id, 2)
    assert steps[0]["seq"] == 3 and status == "awaiting_approval"
