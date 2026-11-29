"""A3: last good response per provider; on failure serve the snapshot with provenance.stale = true."""
import json
from pathlib import Path

import pytest

from vayunetra_api import store
from vayunetra_api.backends import FixtureBackend, LiveBackend, set_backend
from vayunetra_api.core import clock
from vayunetra_api.core.config import get_settings
from vayunetra_api.ingest import http, runner

from .providers import Recorder


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "snapshot_cache_dir", str(tmp_path / "cache"))
    monkeypatch.setattr(http, "SNAPSHOTS_DIR", tmp_path / "golden")
    monkeypatch.setattr(get_settings(), "openaq_api_key", "secret-openaq-key")
    monkeypatch.setattr(get_settings(), "firms_map_key", "secret-firms-key")
    monkeypatch.setattr(runner.openaq, "PACE_S", 0)
    r = Recorder()
    http.set_transport(r.transport())
    yield r, tmp_path
    http.set_transport(None)
    store.reset_live()


def _all_snapshot_text(root: Path) -> str:
    return "".join(p.read_text(encoding="utf-8") + p.name for p in root.rglob("*.json"))


def test_success_saves_snapshot_without_secrets(env):
    r, tmp = env
    runner.run_all(store.reset_live())
    files = sorted(p.relative_to(tmp / "cache").as_posix() for p in (tmp / "cache").rglob("*.json"))
    assert "open-meteo-cams/grid.json" in files and "open-meteo-weather/grid.json" in files
    assert "openaq/locations.json" in files and any(f.startswith("nasa-firms/") for f in files)
    text = _all_snapshot_text(tmp / "cache")
    assert "secret-openaq-key" not in text and "secret-firms-key" not in text
    doc = json.loads((tmp / "cache" / "open-meteo-cams" / "grid.json").read_text(encoding="utf-8"))
    assert set(doc) == {"provider", "key", "fetched_at", "payload"}


def test_outage_serves_snapshot_marked_stale(env, client):
    r, tmp = env
    runner.run_all(store.reset_live())                 # warm snapshots
    r.fail_hosts |= {"api.open-meteo.com", "air-quality-api.open-meteo.com", "api.openaq.org", "firms.modaps.eosdis.nasa.gov"}
    st = store.reset_live()
    runner.run_all(st)                                  # network "off"
    w = next(iter(st.weather.values())).window(None, clock.now())[-1][1]
    assert w.provenance.stale is True
    cams = next(iter(st.cams.values())).window(None, clock.now())[-1][1]
    assert cams.provenance.stale is True
    assert all(r_.provenance.stale for ts in st.readings.values() for _, r_ in ts.window(None, clock.now()))
    assert all(f.provenance.stale for f in st.fires.values()) and st.fires
    for p in ("open-meteo-weather", "open-meteo-cams", "openaq", "nasa-firms"):
        assert st.status[p].ok is False and st.status[p].last_success  # answered, but flagged
    set_backend(LiveBackend())
    try:
        body = client.get("/api/weather/now?lat=17.44&lng=78.47").json()
        assert body["provenance"]["stale"] is True
        assert client.get("/api/air/series?station_id=openaq-101&pollutant=pm25&hours=24").json()[0]["provenance"]["stale"]
        assert client.get("/api/forecast?kind=ward&id=W091&pollutant=pm25").json()["provenance"]["stale"] is True
        for path in ("/api/air/now?ward_id=W091", "/api/air/wards", "/api/air/grid?pollutant=pm25", "/api/air/stations",
                     "/api/weather/wind-field", "/api/episodes", "/api/hotspots", "/api/trust/sources", "/api/fires"):
            assert client.get(path).status_code == 200, path   # network off: everything still answers
    finally:
        set_backend(FixtureBackend())


def test_golden_snapshot_used_when_no_runtime_cache(env):
    r, tmp = env
    runner.run_all(store.reset_live())
    (tmp / "cache").rename(tmp / "golden")              # only committed snapshots remain
    r.fail_hosts.add("air-quality-api.open-meteo.com")
    f = runner.openmeteo.fetch_cams(runner.openmeteo.cams_cells())
    assert f.stale and f.source == "snapshot-golden"


def test_no_snapshot_and_no_network_reports_failure(env):
    r, tmp = env
    r.fail_hosts.add("api.open-meteo.com")
    st = store.reset_live()
    runner.ingest_open_meteo(st)
    assert st.status["open-meteo-weather"].ok is False and st.status["open-meteo-weather"].last_success is None
    assert not st.weather


def test_http_error_status_falls_back_too(env):
    r, tmp = env
    runner.run_all(store.reset_live())
    orig = r.__call__

    def five_hundred(request):
        import httpx
        if request.url.host == "api.open-meteo.com":
            return httpx.Response(503)
        return orig(request)
    http.set_transport(__import__("httpx").MockTransport(five_hundred))
    f = runner.openmeteo.fetch_weather(runner.openmeteo.grid_cells())
    assert f.stale and f.source == "snapshot-cache"
