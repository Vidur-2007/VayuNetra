"""A2: ingestion parsers, runner and write-through row builders, against recorded-shape responses (no network)."""
import json

import pytest

from vayunetra_api import persist, store
from vayunetra_api import schemas as s
from vayunetra_api.backends import LiveBackend
from vayunetra_api.core import clock
from vayunetra_api.core.config import get_settings
from vayunetra_api.ingest import http, openmeteo, runner
from vayunetra_api.ingest.units import to_contract

from .providers import Recorder


@pytest.fixture
def rec(monkeypatch):
    r = Recorder()
    http.set_transport(r.transport())
    st = store.reset_live()
    monkeypatch.setattr(runner.openaq, "PACE_S", 0)
    yield r, st
    http.set_transport(None)
    store.reset_live()


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setattr(get_settings(), "openaq_api_key", "test-openaq-key")
    monkeypatch.setattr(get_settings(), "firms_map_key", "test-firms-key")


def test_unit_conversion():
    assert to_contract("pm25", 42.0, "µg/m³") == (42.0, "ug/m3", None)
    v, u, note = to_contract("no2", 0.02, "ppm")
    assert u == "ug/m3" and v == pytest.approx(37.63, abs=0.01) and "ppm" in note
    assert to_contract("co", 1200.0, "µg/m³")[:2] == (1.2, "mg/m3")
    assert to_contract("co", 1.0, "ppm")[0] == pytest.approx(1.146, abs=0.001)
    with pytest.raises(ValueError):
        to_contract("pm25", 1.0, "ppm")  # particles have no molar mass
    with pytest.raises(ValueError):
        to_contract("pm25", 1.0, "furlongs")


def test_open_meteo_weather_and_cams(rec):
    r, st = rec
    runner.ingest_open_meteo(st)
    assert len(st.weather_cells) == len(openmeteo.grid_cells()) == 30
    assert len(st.cams_cells) == len(openmeteo.cams_cells()) == 9
    grid_stations = [m for m in st.stations.values() if m.kind == "grid"]
    assert len(grid_stations) == 9 and all(m.provider == "open-meteo-cams" and not m.is_simulated for m in grid_stations)
    now = clock.now()
    ws = st.weather[openmeteo.grid_cells()[0].id].window(None, now + clock.timedelta(hours=5)) \
        if hasattr(clock, "timedelta") else None
    from datetime import timedelta
    pts = st.weather[openmeteo.grid_cells()[0].id].window(None, now + timedelta(hours=5))
    origins = {w.provenance.origin for _, w in pts}
    assert origins == {"modelled", "forecast"}  # past = model output, future = forecast
    for t, w in pts:
        assert (w.provenance.origin == "forecast") == (t > now)
        assert w.provenance.provider == "open-meteo-weather" and w.provenance.resolution == "grid-11km"
    c0 = openmeteo.cams_cells()[0]
    co = st.cams[(c0.id, "co")].window(None, now)[-1][1]
    assert co.unit == "mg/m3" and co.value == pytest.approx(0.45)
    assert (c0.id, "nh3") not in st.cams  # all-null series is skipped, never zero-filled
    grid_pm = st.series(openmeteo.grid_station_id(c0), "pm25", 24)
    assert grid_pm and all(r.provenance.origin == "modelled" for r in grid_pm)  # forecast hours never become readings
    assert st.status["open-meteo-cams"].ok and st.status["open-meteo-weather"].ok
    req = next(q for q in r.requests if q.url.host == "api.open-meteo.com")
    assert req.url.params["wind_speed_unit"] == "ms" and req.url.params["timezone"] == "GMT"


def test_openaq_stations_and_hours(rec, keys):
    r, st = rec
    runner.ingest_openaq(st)
    assert set(st.stations) == {"openaq-101", "openaq-202"}  # location without pollutant sensors skipped
    zoo, community = st.stations["openaq-101"], st.stations["openaq-202"]
    assert zoo.kind == "reference" and community.kind == "lowcost" and not zoo.is_simulated
    assert zoo.ward_id.startswith("W")
    pm = st.series("openaq-101", "pm25", 24)
    assert len(pm) == 6
    assert pm[0].provenance.quality_score == pytest.approx(0.46)  # 50 % coverage halves quality
    assert all(x.provenance.origin == "observed" and x.provenance.provider == "openaq" for x in pm)
    no2 = st.series("openaq-101", "no2", 24)[0]
    assert no2.unit == "ug/m3" and no2.value == pytest.approx(37.63, abs=0.01)
    assert any("ppm" in line for line in no2.provenance.lineage)
    assert ("openaq-101", "temperature") not in st.readings
    headers = [q.headers.get("x-api-key") for q in r.requests if q.url.host == "api.openaq.org"]
    assert headers and all(h == "test-openaq-key" for h in headers)
    assert st.status["openaq"].ok


def test_firms(rec, keys):
    r, st = rec
    runner.ingest_firms(st)
    fires = list(st.fires.values())
    assert len(fires) == 2
    assert {f.confidence for f in fires} == {"nominal", "high"}
    assert all(f.provenance.provider == "nasa-firms" and f.provenance.origin == "observed" for f in fires)
    assert st.status["nasa-firms"].ok


def test_missing_keys_mark_sources_not_ok(rec):
    r, st = rec
    runner.run_all(st)
    assert not st.status["openaq"].ok and not st.status["nasa-firms"].ok
    assert st.status["open-meteo-cams"].ok and st.status["osm"].ok
    assert not any(q.url.host in ("api.openaq.org", "firms.modaps.eosdis.nasa.gov") for q in r.requests)


def test_provider_outage_is_isolated(rec, keys):
    r, st = rec
    r.fail_hosts.add("api.open-meteo.com")
    runner.run_all(st)
    assert not st.status["open-meteo-weather"].ok
    assert st.status["open-meteo-cams"].ok and st.status["openaq"].ok and st.status["nasa-firms"].ok


def test_live_endpoints_after_ingest(rec, keys, client):
    from vayunetra_api.backends import set_backend, FixtureBackend
    r, st = rec
    runner.run_all(st)
    set_backend(LiveBackend())
    try:
        w = client.get("/api/weather/now?lat=17.44&lng=78.47")
        assert w.status_code == 200 and s.Weather.model_validate(w.json()).provenance.origin == "modelled"
        stations = client.get("/api/air/stations").json()
        assert {x["id"] for x in stations if x["kind"] not in ("grid", "simulated")} == {"openaq-101", "openaq-202"}
        ser = client.get("/api/air/series?station_id=openaq-101&pollutant=pm25&hours=3").json()
        assert len(ser) == 2  # hourly means are labelled by their start hour: 2 complete hours in a 3 h window
        assert len(client.get("/api/fires?since_h=24").json()) == 2
        srcs = {x["provider"]: x for x in client.get("/api/trust/sources").json()}
        assert set(srcs) == {"openaq", "open-meteo-weather", "open-meteo-cams", "nasa-firms", "osm"}
        assert srcs["openaq"]["freshness_min"] >= 0
        assert client.get("/api/air/series?station_id=nope&pollutant=pm25").status_code == 404
    finally:
        set_backend(FixtureBackend())


def test_persist_rows_carry_full_provenance(rec, keys):
    r, st = rec
    runner.run_all(st)
    reading = st.series("openaq-101", "pm25", 24)[-1]
    row = persist.reading_row(reading)
    for col in ("origin", "provider", "is_simulated", "observed_at", "generated_at", "resolution", "averaging_period",
                "quality_score", "unc_kind", "unc_low", "unc_high", "unc_level", "lineage", "stale"):
        assert col in row
    assert json.loads(row["lineage"]) == reading.provenance.lineage
    assert ":lineage" in persist.SQL["readings"] and "on conflict" in persist.SQL["readings"]
    assert len(persist.ward_rows()) == 144
    assert persist.flush_store(st, None, clock.now()) == []  # no DATABASE_URL: nothing queued
