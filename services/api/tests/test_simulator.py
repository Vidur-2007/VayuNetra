"""A5: simulated low-cost sensors and station health checks."""
from datetime import timedelta

import pytest

from vayunetra_api import geodata, pipeline, store
from vayunetra_api.backends import FixtureBackend, LiveBackend, set_backend
from vayunetra_api.core import clock
from vayunetra_api.engines import health, simulator

from .builders import add_cams, add_series, add_station, add_weather


def _store():
    st = store.Store("test")
    now = clock.now()
    add_weather(st, now)
    add_cams(st, now, hours=96, pm25=40.0, pm10=80.0)
    return st, now


def test_placements_are_spread_and_stable():
    p = simulator.placements()
    assert len(p) == 12 and len({x[1] for x in p}) == 12
    assert [x[0] for x in p] == [f"sim-{i:02d}" for i in range(1, 13)]
    assert all(geodata.ward(x[1]) for x in p)


def test_readings_are_flagged_simulated_and_deterministic():
    a, now = _store()
    b, _ = _store()
    simulator.run(a, None, now)
    simulator.run(b, None, now)
    ra, rb = a.series("sim-03", "pm25", 72, now), b.series("sim-03", "pm25", 72, now)
    assert len(ra) == 72 and [x.value for x in ra] == [x.value for x in rb]
    for r in ra:
        p = r.provenance
        assert (p.origin, p.provider, p.is_simulated) == ("simulated", "sensor-sim", True)
    assert all(a.stations[f"sim-{i:02d}"].kind == "simulated" and a.stations[f"sim-{i:02d}"].is_simulated for i in range(1, 13))
    assert simulator.run(a, now, now) == 0  # an hour is simulated once


def test_sensor_tracks_truth_with_noise():
    st, now = _store()
    simulator.run(st, None, now)
    vals = [r.value for r in st.series("sim-03", "pm25", 24, now)]
    gain = dict((x[0], x[4]) for x in simulator.placements())["sim-03"]
    mean = sum(vals) / len(vals)
    assert mean == pytest.approx(40 * gain, rel=0.1)
    assert len(set(vals)) > 10  # noisy, not constant


def test_health_flags_built_in_faults():
    st, now = _store()
    pipeline.process(st, now)
    h = {sid: m.health for sid, m in st.stations.items() if m.kind == "simulated"}
    assert h["sim-07"] == "drift" and h["sim-11"] == "flatline"
    assert sum(v == "ok" for v in h.values()) == 10
    assert any("neighbours" in r for r in st.stations["sim-07"].health_reasons)


def test_health_stale_offline_flatline_range():
    st, now = _store()
    w = geodata.ward("W091")
    add_station(st, "ref-stale", w.lat, w.lng)
    add_series(st, "ref-stale", "pm25", [50.0] * 10, now - timedelta(hours=3))
    add_station(st, "ref-off", w.lat, w.lng)
    add_series(st, "ref-off", "pm25", [50.0] * 10, now - timedelta(hours=8))
    add_station(st, "ref-flat", w.lat, w.lng)
    add_series(st, "ref-flat", "pm25", [61.0, 55.0] + [42.0] * 6, now)
    add_station(st, "ref-range", w.lat, w.lng)
    add_series(st, "ref-range", "pm25", [50, 1500, 60, 1800, 55, 1900], now)
    add_station(st, "ref-ok", w.lat, w.lng)
    add_series(st, "ref-ok", "pm25", [50.0 + i for i in range(24)], now)
    add_station(st, "ref-flatco", w.lat, w.lng)
    add_series(st, "ref-flatco", "pm25", [50.0 + i for i in range(24)], now)
    add_series(st, "ref-flatco", "co", [0.4] * 24, now)
    got = {sid: health.check(st, sid, now)[0] for sid in ("ref-stale", "ref-off", "ref-flat", "ref-range", "ref-ok", "ref-flatco")}
    assert got == {"ref-stale": "stale", "ref-off": "offline", "ref-flat": "flatline", "ref-range": "drift", "ref-ok": "ok",
                   "ref-flatco": "ok"}   # a flat CO channel does not take PM detection offline
    assert "gas channel" in health.check(st, "ref-flatco", now)[1][0]


def test_stations_endpoint_shows_health_and_simulated(client):
    st = store.reset_live()
    now = clock.now()
    add_weather(st, now)
    add_cams(st, now, hours=96)
    pipeline.process(st, now)
    set_backend(LiveBackend())
    try:
        rows = {x["id"]: x for x in client.get("/api/air/stations").json()}
        assert rows["sim-11"]["health"] == "flatline" and rows["sim-07"]["health"] == "drift"
        assert all(rows[f"sim-{i:02d}"]["is_simulated"] and rows[f"sim-{i:02d}"]["kind"] == "simulated" for i in range(1, 13))
        assert rows["sim-01"]["naqi"]["provenance"]["is_simulated"] is True
        assert rows["sim-01"]["naqi"]["sufficient"] is False  # PM-only sensor
        assert all(r["provenance"]["origin"] == "simulated"
                   for r in client.get("/api/air/series?station_id=sim-01&pollutant=pm25&hours=12").json())
    finally:
        set_backend(FixtureBackend())
        store.reset_live()
