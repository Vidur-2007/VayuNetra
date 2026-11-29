"""Integration I2: Part B mounted in Part A's app, PORTS_MODE=inproc, B's handler on A's event bus.
Skipped when Part B (services/intel) or its dependencies are not installed (A's own venv)."""
import importlib.util
import os
import tempfile
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vayunetra_api import integration
from vayunetra_api import schemas as s
from vayunetra_api.core import clock, events
from vayunetra_api.core.config import REPO_DIR, get_settings

# Detect Part B without importing it: importing would read its settings before the fixture isolates them.
HAVE_B = (REPO_DIR / "services" / "intel" / "vayunetra_intel").is_dir() and importlib.util.find_spec("langgraph") is not None
pytestmark = pytest.mark.skipif(not HAVE_B, reason="Part B (services/intel) or its dependencies not installed")
_TMP = tempfile.mkdtemp(prefix="vn-integration-")


def _isolate_b(monkeypatch):
    """Part B exactly as its own harness runs it: temp SQLite (never services/intel/.local/intel.db, which the dev
    servers use), no LLM keys, inline runs. Part A's settings are cached first, so none of this reaches Part A."""
    get_settings()
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{Path(_TMP, 'intel.db').as_posix()}")
    for k, v in (("GEMINI_API_KEY", ""), ("GROQ_API_KEY", ""), ("DEMO_MODE", "false"), ("AGENT_STEP_DELAY_S", "0"),
                 ("RUN_INLINE", "true")):
        monkeypatch.setenv(k, v)
    try:
        from py_vapid import Vapid02
        v = Vapid02()
        v.generate_keys()
        monkeypatch.setenv("VAPID_PRIVATE_KEY", v.private_pem().decode())
    except ImportError:
        pass


@pytest.fixture
def app(monkeypatch):
    _isolate_b(monkeypatch)
    monkeypatch.setattr(get_settings(), "mount_intel", True)
    a = FastAPI()
    assert integration.mount(a)
    integration.start()
    yield a
    integration.stop()
    integration._mounted = False


def test_ports_mode_is_inproc_and_calls_a(app):
    assert os.environ["PORTS_MODE"] == "inproc"
    from vayunetra_intel import ports
    p = ports.get_ports() if hasattr(ports, "get_ports") else ports.ports()
    assert type(p).__name__ == "InprocPorts"
    assert p.replay_clock() is not None   # a real call into vayunetra_api.engines.ports_impl


def test_b_routes_served_from_a_app_with_b_error_codes(app):
    c = TestClient(app)
    assert c.get("/api/mitigation/actions").status_code == 200
    assert c.get("/api/incidents").status_code == 200
    r = c.get("/api/incidents/does-not-exist")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"   # B's envelope, not flattened


def test_a_pollution_event_on_the_bus_opens_a_b_incident(app):
    from vayunetra_intel.store import store as intel_store
    before = set(intel_store.incidents)
    ev = s.PollutionEvent(id="evt-int-test-1", ward_id="W121", lat=17.4849, lng=78.4138, pollutant="pm25", value=180,
                          baseline=45, z=6.2, detected_at=clock.iso(clock.now()), station_ids=["cpcb-site_294"],
                          severity="severe", is_replay=True)
    events.emit("pollution_event", ev)
    new = set(intel_store.incidents) - before
    assert len(new) == 1
    inc = intel_store.incidents[new.pop()]
    assert inc["ward_id"] == "W121" and inc["is_replay"] is True
    events.emit("pollution_event", ev)                      # the same event again does not open a second incident
    assert len(set(intel_store.incidents) - before) == 1


def test_demo_reset_removes_replay_incidents_and_keeps_the_seed(app):
    from vayunetra_intel.store import store as intel_store
    seed = {i for i, v in intel_store.incidents.items() if not v.get("is_replay")}
    # a ward + pollutant no other test uses: B merges events for the same ward and pollutant within 3 h
    ev = s.PollutionEvent(id="evt-int-reset-1", ward_id="W140", lat=17.4530, lng=78.5280, pollutant="pm10", value=420,
                          baseline=90, z=7.0, detected_at=clock.iso(clock.now()), station_ids=["cpcb-site_5600"],
                          severity="severe", is_replay=True)
    events.emit("pollution_event", ev)
    assert any("evt-int-reset-1" in i for i in intel_store.incidents)
    out = integration.reset_demo()
    assert out["intel"] == "reset"
    assert not any("evt-int-reset-1" in i for i in intel_store.incidents)
    assert seed <= set(intel_store.incidents)                 # B's demo seed (fixture incidents) is back
    events.emit("pollution_event", ev)                        # the same replay event opens a fresh incident again
    assert any("evt-int-reset-1" in i for i in intel_store.incidents)
