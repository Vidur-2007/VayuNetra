"""Serverless mode (Vercel): the shared app_state table (here on SQLite), live-store snapshots, leases, the shared
replay rebuilt on another instance without re-running handlers, refresh rules, the cron route and the Vercel entry
point (api/index.py)."""
import importlib.util
import sys
import time
from pathlib import Path

import pytest
from sqlalchemy import create_engine

from vayunetra_api import pipeline, replay, serverless, store
from vayunetra_api.core import clock, events
from vayunetra_api.core.config import get_settings
from vayunetra_api.engines import airquality

EP = "construction_synthetic"
REPO = Path(__file__).resolve().parents[3]


@pytest.fixture
def shared(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "serverless", True)
    serverless.use_engine(create_engine(f"sqlite:///{(tmp_path / 'state.db').as_posix()}"))
    yield
    serverless.use_engine(None)


def _other_instance():
    """Forget what this process loaded, as a fresh function instance would."""
    serverless._loaded.update({k: -1 for k in serverless._loaded})
    serverless._last_check = 0.0


def _naqi(st):
    cur = airquality.compute_all(st, st.processed_until)
    return {w: (n.value, n.band) for w, n in cur["ward"].items()}


def test_store_snapshot_round_trip_serves_identical_naqi():
    ep = replay.get_episode(EP)
    st = replay.load(ep)
    t = clock.parse(ep.start_at)
    pipeline.process(st, t, detect_from=t)
    back = serverless.load_store(serverless.dump_store(st))
    assert back.lock is not st.lock and back.processed_until == st.processed_until
    assert len(back.readings) == len(st.readings) and back.stations.keys() == st.stations.keys()
    assert _naqi(back) == _naqi(st)


def test_versions_and_own_changes(shared):
    assert serverless.versions() == {"live": 0, "replay": 0, "intel": 0}
    serverless._loaded["intel"] = 0
    serverless._intel_changed()
    assert serverless.versions()["intel"] == 1 and serverless._loaded["intel"] == 1   # own change: no reload
    assert serverless.put("intel", None, keep_data=True) == 2                          # someone else's
    assert serverless._loaded["intel"] == 1


def test_leases_exclude_others_until_released_or_expired(shared):
    assert serverless.acquire("ingest", "a", 60)
    assert not serverless.acquire("ingest", "b", 60)
    assert serverless.acquire("ingest", "a", 60)                  # the holder may re-take it
    serverless.release("ingest", "b")                             # not b's to release
    assert not serverless.acquire("ingest", "b", 60)
    serverless.release("ingest", "a")
    assert serverless.acquire("ingest", "b", 60)
    time.sleep(0.05)
    assert serverless.acquire("ingest", "c", 0.01)                # b stopped renewing: expired


def test_another_instance_loads_the_published_live_snapshot(shared):
    ep = replay.get_episode(EP)
    st = replay.load(ep)
    t = clock.parse(ep.start_at)
    pipeline.process(st, t, detect_from=t)
    st.replay_episode = None                                      # stands in for an ingested live store
    serverless.publish_live(st)
    before = store.live
    try:
        store.replace_live(store.Store("live"))
        _other_instance()
        assert "live" in serverless.sync(force=True)
        assert _naqi(store.live) == _naqi(st)
        assert serverless.sync(force=True) == set()               # nothing new
    finally:
        store.replace_live(before)


def test_shared_replay_is_rebuilt_elsewhere_without_rerunning_handlers(shared):
    handled = []
    off = events.on("pollution_event", handled.append)
    try:
        replay.start(EP)
        for _ in range(8):
            replay.step(1)
        here = replay.state()
        naqi_here = _naqi(store.current())
        events_here = len(handled)
        replay.reset()                                            # "another instance": nothing local
        _other_instance()
        assert "replay" in serverless.sync(force=True)
        there = replay.state()
        assert (there.episode_id, there.clock, there.step_h) == (here.episode_id, here.clock, here.step_h)
        assert _naqi(store.current()) == naqi_here
        assert len(handled) == events_here                        # B was not asked to open incidents again
        replay.stop()
        replay.start(EP)                                          # restart from the shared state too
        _other_instance()
        replay.reset()
        serverless.sync(force=True)
        assert replay.state().clock == clock.iso(clock.parse(replay.get_episode(EP).start_at))
        replay.stop()
        _other_instance()
        serverless.sync(force=True)
        assert not replay.state().active
    finally:
        off()
        replay.reset()


def test_refresh_is_skipped_when_fresh_or_busy(shared, monkeypatch):
    from vayunetra_api.ingest import runner
    ran = []
    monkeypatch.setattr(runner, "run_all", lambda st, **kw: ran.append(kw))
    monkeypatch.setattr(serverless, "drive_pending", lambda deadline: [])
    before = store.live
    try:
        store.replace_live(store.Store("live"))
        assert serverless.refresh()["status"] == "refreshed" and ran == [{"firms_days": 7}]   # first: 7 days of fires
        assert serverless.refresh()["status"] == "fresh"
        assert serverless.refresh(force=True)["status"] == "refreshed" and ran[-1] == {"firms_days": 2}
        assert serverless.acquire("ingest", "someone", 300)
        assert serverless.refresh(force=True)["status"] == "busy"
    finally:
        store.replace_live(before)


def test_cron_route_needs_the_secret(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "cron_secret", "s3cret")
    monkeypatch.setattr(serverless, "refresh", lambda force=False: {"status": "refreshed", "force": force})
    assert client.get("/api/cron/refresh").status_code == 401
    assert client.get("/api/cron/refresh", headers={"Authorization": "Bearer nope"}).status_code == 401
    r = client.get("/api/cron/refresh", headers={"Authorization": "Bearer s3cret"})
    assert r.status_code == 200 and r.json() == {"status": "refreshed", "force": True}
    assert client.post("/api/refresh").json() == {"status": "refreshed", "force": False}


def test_refresh_routes_are_inert_without_serverless(client):
    assert client.post("/api/refresh").json() == {"status": "not_serverless"}


def test_vercel_entry_point_restores_the_original_path(monkeypatch):
    from fastapi.testclient import TestClient
    for k in ("SERVERLESS", "PORTS_MODE", "ENABLE_SCHEDULER", "AGENT_STEP_DELAY_S", "SNAPSHOT_CACHE_DIR",
              "VAYUNETRA_LOCAL_DIR"):
        monkeypatch.setenv(k, "x")                                # setdefault keeps these; restored afterwards
    spec = importlib.util.spec_from_file_location("vercel_index", REPO / "api" / "index.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    with TestClient(mod.app) as c:
        direct = c.get("/api/health").json()
        rewritten = c.get("/api/index?__vn_path=health").json()
        assert rewritten["ok"] and rewritten["versions"] == direct["versions"]
        r = c.get("/api/air/wards?__vn_path=air/wards")          # original path kept, helper param dropped
        assert r.status_code == 200
        assert c.get("/api/index?__vn_path=meta/wards").json()["type"] == "FeatureCollection"
    sys.modules.pop("vercel_index", None)
