"""A14 / A15 / A20: trained forecast serving, CAMS fallback, episodes during the Diwali replay, SHAP drivers."""
from datetime import timedelta

import pytest

from vayunetra_api import provenance as pv
from vayunetra_api import replay, store
from vayunetra_api import schemas as s
from vayunetra_api.backends import FixtureBackend, LiveBackend, set_backend
from vayunetra_api.core import clock
from vayunetra_api.engines import forecast as F
from vayunetra_api.ingest.openmeteo import cams_cells
from vayunetra_api.store import GridValue

from .builders import add_weather


@pytest.fixture
def diwali():
    replay.start("diwali_2025")     # conftest resets replay around every test
    yield store.current()
    replay.reset()


def test_model_forecast_for_a_demo_ward(diwali):
    fc = F.forecast(diwali, "ward", "W091", "pm25", explain=True)
    assert fc.model_version == "vayunetra-forecast@v1"
    assert [p.horizon_h for p in fc.points][:24] == list(range(1, 25)) and fc.points[-1].horizon_h == 72
    for p in fc.points:
        assert p.p10 <= p.p50 <= p.p90 and p.cams is not None and p.persistence is not None
    assert fc.provenance.origin == "replay" and fc.provenance.uncertainty.kind == "interval"
    assert len(fc.drivers) == 5 and all(isinstance(d.impact, float) for d in fc.drivers)
    assert F.forecast(diwali, "ward", "W091", "pm25").drivers is None


def test_station_forecast_and_naqi(diwali):
    fc = F.forecast(diwali, "station", "cpcb-site_294", "pm25")   # Sanathnagar reports no PM10 in this window
    assert fc and fc.provenance.lineage[1].startswith("station:cpcb-site_294")
    nq = F.forecast(diwali, "ward", "W091", "naqi")
    assert nq.pollutant == "naqi" and all(0 <= p.p10 <= p.p50 <= p.p90 <= 500 for p in nq.points)
    assert "PM2.5 and PM10" in nq.provenance.uncertainty.note


def test_cams_fallback_without_station_history():
    st = store.Store("t")
    now = clock.now().replace(minute=0, second=0, microsecond=0)
    add_weather(st, now)
    for cell in cams_cells():
        for h in range(0, 73):
            t = now + timedelta(hours=h)
            st.add_cams(cell, "pm25", t, GridValue(40.0, "ug/m3", pv.make("forecast", "open-meteo-cams", "grid-0.4deg", observed_at=t)))
    fc = F.forecast(st, "ward", "W091", "pm25", now)
    assert fc.model_version.endswith("+cams-fallback") and "CAMS fallback" in fc.provenance.uncertainty.note
    r = F.meta()["cams_ratio_quantiles"]["pm25"]["24"]
    p24 = next(p for p in fc.points if p.horizon_h == 24)
    assert p24.p50 == pytest.approx(40 * r[1], abs=0.1) and p24.cams == 40.0


def test_diwali_episode_appears_during_replay(diwali):
    assert F.episodes(diwali) == []                      # noon IST on Diwali: no exceedance forecast yet
    for _ in range(11):
        replay.step(1)                                  # 22:30 IST, after the fireworks peak
    eps = F.episodes(store.current())
    assert eps
    top = eps[0]
    assert top.probability >= 0.9 and top.graded_stage in ("I", "II", "III", "IV")
    assert top.start_at and top.peak_at and top.peak_value > 200 and top.duration_h >= 1
    s.Episode.model_validate(top.model_dump())


def test_live_endpoints_use_the_trained_model(client, diwali):
    set_backend(LiveBackend())
    try:
        f = client.get("/api/forecast?kind=ward&id=W091&pollutant=pm25&explain=true").json()
        assert f["model_version"] == "vayunetra-forecast@v1" and f["drivers"]
        assert client.get("/api/episodes").status_code == 200
        assert client.post("/api/ports/episode", json={"ward_id": "W091"}).status_code == 200
    finally:
        set_backend(FixtureBackend())
