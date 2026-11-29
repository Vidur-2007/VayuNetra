"""A4: station and ward NAQI from the store, and the /api/air/now|stations|wards endpoints in live mode."""
import pytest

from vayunetra_api import geodata, store
from vayunetra_api import schemas as s
from vayunetra_api.backends import FixtureBackend, LiveBackend, set_backend
from vayunetra_api.core import clock
from vayunetra_api.engines import airquality, naqi
from vayunetra_api.geo import haversine_km

from .builders import add_cams, add_series, add_station, add_weather

W = geodata.ward("W091")  # Khairatabad


@pytest.fixture
def st():
    s_ = store.reset_live()
    now = clock.now()
    add_weather(s_, now)
    add_cams(s_, now)
    add_station(s_, "ref-1", W.lat + 0.01, W.lng)
    add_series(s_, "ref-1", "pm25", [100.0] * 12 + [40.0] * 12, now)   # 24 h mean 70
    add_series(s_, "ref-1", "pm10", [120.0] * 24, now)
    add_series(s_, "ref-1", "no2", [30.0] * 24, now)
    add_series(s_, "ref-1", "o3", [20.0] * 16 + [90.0] * 8, now)       # max 8 h mean 90
    yield s_
    store.reset_live()


@pytest.fixture
def live(client, st):
    set_backend(LiveBackend())
    yield client
    set_backend(FixtureBackend())


def test_station_naqi_uses_cpcb_averages(st):
    n = airquality.station_naqi(st, "ref-1", clock.now())
    expected = naqi.compute({"pm25": 70, "pm10": 120, "no2": 30, "o3": 90})
    assert (n.value, n.band, n.dominant, n.sufficient) == (expected.value, expected.band, "pm25", True)
    assert n.sub_indices["o3"] == naqi.round_half_up(naqi.sub_index("o3", 90))
    assert n.provenance.origin == "observed" and n.provenance.averaging_period == "24h"
    assert n.provenance.uncertainty.kind == "quality" and n.provenance.uncertainty.level == "high"


def test_incomplete_day_is_not_averaged(st):
    add_station(st, "ref-2", W.lat, W.lng + 0.01)
    add_series(st, "ref-2", "pm25", [80.0] * 10, clock.now())
    assert airquality.station_naqi(st, "ref-2", clock.now()) is None


def test_ward_naqi_interpolated_near_station_and_modelled_far(st):
    cur = airquality.compute_all(st, clock.now())
    near = cur["ward"]["W091"]
    assert near.provenance.origin == "interpolated"
    assert near.value == airquality.station_naqi(st, "ref-1", clock.now()).value
    assert near.provenance.uncertainty.kind == "interval"
    assert near.provenance.uncertainty.low <= near.value <= near.provenance.uncertainty.high
    assert "station:ref-1" in near.provenance.lineage
    far_id = max(geodata.wards(), key=lambda wid: haversine_km(W.lat, W.lng, geodata.ward(wid).lat, geodata.ward(wid).lng))
    far = cur["ward"][far_id]
    assert far.provenance.origin == "modelled"  # CAMS only
    assert far.value == naqi.compute({"pm25": 30, "pm10": 60, "no2": 20}).value
    assert len(cur["ward"]) == len(geodata.wards())


def test_simulated_and_unhealthy_stations_never_enter_ward_naqi(st):
    add_station(st, "sim-x", W.lat, W.lng, kind="simulated", provider="sensor-sim")
    add_series(st, "sim-x", "pm25", [400.0] * 24, clock.now(), origin="simulated", provider="sensor-sim", is_simulated=True)
    add_station(st, "ref-bad", W.lat - 0.005, W.lng, health="flatline")
    add_series(st, "ref-bad", "pm25", [400.0] * 24, clock.now())
    before = airquality.station_naqi(st, "ref-1", clock.now()).value
    assert airquality.compute_all(st, clock.now())["ward"]["W091"].value == before
    assert airquality.station_naqi(st, "sim-x", clock.now()).provenance.is_simulated


def test_live_air_endpoints(live):
    a = live.get("/api/air/now?ward_id=W091")
    assert a.status_code == 200, a.text
    body = s.AirNow.model_validate(a.json())
    assert body.place.ward_id == "W091" and body.naqi.provenance.origin == "interpolated"
    pm = next(r for r in body.readings if r.pollutant == "pm25")
    assert pm.station_id == "ref-1" and pm.value == 40.0
    assert next(r for r in body.readings if r.pollutant == "so2" or r.pollutant == "pm10").station_id
    assert body.cigarettes_equiv == round(70 / 22, 1)
    by_point = live.get(f"/api/air/now?lat={W.lat}&lng={W.lng}").json()
    assert by_point["place"]["ward_id"] == "W091" and by_point["place"]["lat"] == W.lat
    assert live.get("/api/air/now?lat=28.61&lng=77.21").json()["error"]["code"] == "outside_coverage"
    assert live.get("/api/air/now?ward_id=W999").status_code == 404

    wards = live.get("/api/air/wards").json()
    assert len(wards) == 144
    for w in wards:
        s.WardNaqi.model_validate(w)
    stations = {x["id"]: x for x in live.get("/api/air/stations").json()}
    assert stations["ref-1"]["naqi"]["value"] == body.naqi.value
    assert stations["cams-17.43_78.44"]["kind"] == "grid" and stations["cams-17.43_78.44"]["naqi"]["provenance"]["origin"] == "modelled"
