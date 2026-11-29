"""A9: 1 km IDW grid with cross-validated intervals, DBSCAN hotspots with exposure priority, live endpoints."""
import math
from datetime import timedelta

import numpy as np
import pytest

from vayunetra_api import geo, geodata, replay, store
from vayunetra_api import schemas as s
from vayunetra_api.backends import FixtureBackend, LiveBackend, set_backend
from vayunetra_api.core import clock
from vayunetra_api.engines import hotspots

from .builders import add_cams, add_series, add_station, add_weather

W = geodata.ward("W091")


def _store(levels: dict[str, float], hours: int = 6):
    st = store.Store("test")
    now = clock.now().replace(minute=0, second=0, microsecond=0)
    add_weather(st, now)
    add_cams(st, now, hours=hours, pm25=35.0, pm10=70.0)
    offsets = {"a": (0.0, 0.0), "b": (0.008, 0.006), "c": (-0.007, 0.009), "far": (0.15, -0.12)}
    for k, v in levels.items():
        dlat, dlng = offsets[k]
        add_station(st, f"ref-{k}", W.lat + dlat, W.lng + dlng)
        add_series(st, f"ref-{k}", "pm25", [v] * hours, now)
        add_series(st, f"ref-{k}", "pm10", [v * 1.8] * hours, now)
    return st, now


def test_cells_cover_ghmc_at_1km():
    c = hotspots.cells()
    assert 400 < len(c.lat) < 700 and len(c.ward) == len(c.lat)
    assert all(geodata.ward(w) for w in set(c.ward))
    assert np.allclose(np.diff(np.unique(c.lat)), 0.01, atol=1e-6)


def test_idw_reproduces_stations_and_falls_back_to_cams():
    st, now = _store({"a": 60, "b": 64, "c": 58, "far": 40})
    g = hotspots.grid(st, "pm25", now)
    c = hotspots.cells()
    i_near = int(np.argmin((c.lat - W.lat) ** 2 + (c.lng - W.lng) ** 2))
    assert g.value[i_near] == pytest.approx(60, abs=5)
    i_far = int(np.argmax([geo.haversine_km(W.lat, W.lng, la, lo) for la, lo in zip(c.lat, c.lng)]))
    assert g.nearest_km[i_far] > hotspots.RADIUS_KM and g.value[i_far] == pytest.approx(35, abs=0.5)  # CAMS only
    assert g.rmse is not None and g.rmse >= 0
    assert np.all(g.low <= g.value) and np.all(g.value <= g.high)
    assert (g.high[i_far] - g.low[i_far]) == pytest.approx(0.8 * 35, abs=0.5)  # +/-40 % where only CAMS


def test_hotspot_detected_with_priority_and_sites():
    st, now = _store({"a": 180, "b": 170, "c": 175})
    hs = hotspots.detect(st, now)
    assert len(hs) == 1
    h = hs[0]
    assert h.severity == "severe" and h.peak_pm25 >= 150
    assert "W091" in h.ward_ids
    ring = h.polygon.coordinates[0]
    assert ring[0] == ring[-1] and len(ring) >= 4
    assert geo.point_in_geometry(h.centroid[0], h.centroid[1], h.polygon.model_dump())
    f = {x.name: x.value for x in h.factors}
    assert set(f) == {"severity", "duration", "population_est", "sensitive_sites"}
    assert h.exposure_priority == pytest.approx(math.prod(f.values()), rel=1e-3)
    assert h.sensitive_sites and all(x.name for x in h.sensitive_sites)
    assert h.provenance.origin == "interpolated" and h.provenance.uncertainty.kind == "interval"
    assert "population_est" in h.provenance.uncertainty.note


def test_hotspot_tracked_across_hours_then_cleared():
    st, now = _store({"a": 180, "b": 170, "c": 175}, hours=8)
    first = hotspots.detect(st, now - timedelta(hours=2))[0]
    second = hotspots.detect(st, now - timedelta(hours=1))[0]
    assert second.id == first.id and second.duration_h == first.duration_h + 1
    for k in "abc":
        add_series(st, f"ref-{k}", "pm25", [40.0], now)
        add_series(st, f"ref-{k}", "pm10", [72.0], now)
    assert hotspots.detect(st, now) == [] and st.hotspots == []


def test_clean_air_has_no_hotspots():
    st, now = _store({"a": 40, "b": 45, "c": 38})
    assert hotspots.detect(st, now) == []


def test_live_grid_and_hotspots_endpoints(client):
    st, now = _store({"a": 180, "b": 170, "c": 175})
    hotspots.detect(st, now)
    store.live = st
    set_backend(LiveBackend())
    try:
        g = client.get("/api/air/grid?pollutant=pm25").json()
        gc = s.GridCollection.model_validate(g)
        assert len(gc.features) == len(hotspots.cells().lat)
        lng, lat = gc.features[0].geometry.coordinates
        assert 78 < lng < 79 and 17 < lat < 18
        assert {f.properties.provenance.resolution for f in gc.features} == {"grid-1km"}
        hs = client.get("/api/hotspots").json()
        assert len(hs) == 1
        s.Hotspot.model_validate(hs[0])
    finally:
        set_backend(FixtureBackend())
        store.reset_live()


def test_synthetic_construction_replay_produces_a_tracked_hotspot():
    try:
        replay.start("construction_synthetic")
        seen = []
        for _ in range(9):
            replay.step(1)
            seen.append([(h.id, h.duration_h, h.severity) for h in store.current().hotspots])
        flat = [x for hour in seen for x in hour]
        assert flat, "the synthetic dust plume should produce a hotspot"
        ids = {x[0] for x in flat}
        assert len(ids) == 1 and max(x[1] for x in flat) >= 3
        assert any(x[2] in ("severe", "critical") for x in flat)  # PM10-driven severity
        assert all(h.provenance.origin == "replay" for hour in [store.current().hotspots] for h in hour)
    finally:
        replay.reset()


def test_placement_suggestions_spread_and_avoid_covered_areas(client):
    from vayunetra_api.engines import placement
    st, now = _store({"a": 40, "b": 45, "c": 38})
    sug = placement.suggest(st, 5)
    assert len(sug) == 5 and len({x["ward_id"] for x in sug}) >= 4
    gains = [x["covered_population_est"] for x in sug]
    assert gains == sorted(gains, reverse=True)
    for x in sug:   # never next to an existing healthy station
        assert min(geo.haversine_km(x["lat"], x["lng"], m.lat, m.lng) for m in st.stations.values() if m.kind != "grid") > 3
    assert client.get("/api/air/placement?k=3").status_code == 200
