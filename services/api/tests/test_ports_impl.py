"""A0.4 + A10: ports_impl matches master §9.2, every live port returns contract data, /api/ports serves them over HTTP."""
import inspect
from datetime import timedelta

import pytest
from pydantic import TypeAdapter

from vayunetra_api import geodata, pipeline, replay, store
from vayunetra_api import provenance as pv
from vayunetra_api import schemas as s
from vayunetra_api.backends import FixtureBackend, LiveBackend, set_backend
from vayunetra_api.core import clock
from vayunetra_api.engines import ports_impl
from vayunetra_api.ingest.openmeteo import cams_cells
from vayunetra_api.store import GridValue

from . import spec
from .builders import add_cams, add_series, add_station, add_weather

W = geodata.ward("W091")


def test_port_functions_match_master_spec():
    expected = spec.port_signatures()
    assert len(expected) == 13
    assert {f.__name__ for f in ports_impl.PORT_FUNCTIONS} == set(expected)
    for name, params in expected.items():
        assert list(inspect.signature(getattr(ports_impl, name)).parameters) == params, f"{name}: parameters differ"


@pytest.fixture
def st():
    s_ = store.reset_live()
    now = clock.now().replace(minute=0, second=0, microsecond=0)
    add_weather(s_, now, hours=72)
    add_cams(s_, now, hours=72, pm25=45.0, pm10=90.0)
    for cell in cams_cells():                                 # CAMS forecast hours for the interim forecast
        for pol, v in (("pm25", 45.0), ("pm10", 90.0)):
            for h in range(-30, 73):
                t = now + timedelta(hours=h)
                s_.add_cams(cell, pol, t, GridValue(v, "ug/m3", pv.make("forecast" if h > 0 else "modelled",
                                                                        "open-meteo-cams", "grid-0.4deg", observed_at=t)))
    add_station(s_, "ref-1", W.lat, W.lng)
    add_series(s_, "ref-1", "pm25", [50.0 + (i % 7) for i in range(48)], now)     # varied: a constant series is a flatline
    add_series(s_, "ref-1", "pm10", [95.0 + (i % 5) for i in range(48)], now)
    add_series(s_, "ref-1", "no2", [25.0 + (i % 3) for i in range(48)], now)
    s_.add_fire(s.Fire(id="f1", lat=W.lat + 0.05, lng=W.lng, detected_at=clock.iso(now - timedelta(hours=2)), frp=10,
                         confidence="nominal", provenance=pv.make("observed", "nasa-firms", "point-375m")))
    pipeline.process(s_, now)
    yield s_
    store.reset_live()


CALLS = {
    "naqi_now": ({"ward_id": "W091"}, s.Naqi),
    "readings_near": ({"lat": W.lat, "lng": W.lng, "radius_km": 3.0, "hours": 6}, list[s.Reading]),
    "series": ({"station_id": "ref-1", "pollutant": "pm25", "hours": 12}, list[s.Reading]),
    "weather_at": ({"lat": W.lat, "lng": W.lng, "at": None}, s.Weather),
    "wind_history": ({"lat": W.lat, "lng": W.lng, "hours": 12}, list[s.Weather]),
    "fires_near": ({"lat": W.lat, "lng": W.lng, "radius_km": 10.0, "hours": 24}, list[s.Fire]),
    "features_near": ({"lat": W.lat, "lng": W.lng, "radius_km": 1.5, "kinds": ["school", "hospital"]}, s.MapFeatureCollection),
    "forecast": ({"kind": "ward", "id": "W091", "pollutant": "pm25"}, s.Forecast),
    "episode": ({"ward_id": "W091"}, s.Episode),
    "hotspots": ({}, list[s.Hotspot]),
    "ward_series": ({"ward_id": "W091", "pollutant": "pm25", "hours": 6}, list[s.Reading]),
    "weather_normalised": ({"ward_id": "W091", "pollutant": "pm25", "hours": 6}, list[s.ForecastPoint]),
}


@pytest.mark.parametrize("name", sorted(CALLS))
def test_live_port_returns_contract_data(st, name):
    kwargs, schema = CALLS[name]
    if "at" in kwargs:
        kwargs = {**kwargs, "at": clock.now()}
    out = getattr(ports_impl, name)(**kwargs)
    TypeAdapter(schema).validate_python(out if not hasattr(out, "model_dump") else out.model_dump())
    if isinstance(out, list) and name != "hotspots":
        assert out, f"{name} returned nothing"


def test_port_details(st):
    assert len(ports_impl.series("ref-1", "pm25", 12)) == 12
    assert {r.station_id for r in ports_impl.readings_near(W.lat, W.lng, 3, 2)} >= {"ref-1"}
    assert [f.id for f in ports_impl.fires_near(W.lat, W.lng, 10, 24)] == ["f1"]
    assert ports_impl.fires_near(W.lat, W.lng, 2, 24) == []
    wh = ports_impl.wind_history(W.lat, W.lng, 12)
    assert len(wh) == 12 and wh == sorted(wh, key=lambda w: w.provenance.observed_at)
    ws = ports_impl.ward_series("W091", "pm25", 6)
    assert len(ws) == 6 and all(r.station_id == "ward:W091" for r in ws)
    fc = ports_impl.forecast("ward", "W091", "pm25")
    assert fc.model_version == "vayunetra-forecast@v1" and all(p.p10 <= p.p50 <= p.p90 for p in fc.points)
    assert "quantile models" in fc.provenance.uncertainty.note and "station:ref-1" in fc.provenance.lineage[1]
    assert abs((ports_impl.replay_clock() - clock.now()).total_seconds()) < 2  # real time when no replay runs
    for fn, args in ((ports_impl.naqi_now, ("W999",)), (ports_impl.series, ("nope", "pm25", 3)),
                     (ports_impl.features_near, (W.lat, W.lng, 1, ["airports"]))):
        with pytest.raises(LookupError):
            fn(*args)
    wn = ports_impl.weather_normalised("W091", "pm25", 12)
    assert len(wn) == 12 and all(p.p10 <= p.p50 <= p.p90 and p.observed is not None and p.horizon_h <= 0 for p in wn)


def test_ports_follow_the_replay_clock():
    try:
        replay.start("construction_synthetic")
        assert clock.iso(ports_impl.replay_clock()) == "2026-11-10T00:30:00Z"
        series = ports_impl.series("syn-con-1", "pm10", 3)
        assert series and all(r.provenance.origin == "replay" for r in series)
        assert max(r.provenance.observed_at for r in series) <= "2026-11-10T00:30:00Z"
    finally:
        replay.reset()


def test_ports_over_http(client, st):
    set_backend(LiveBackend())
    try:
        listing = {x["name"]: x for x in client.get("/api/ports").json()}
        assert set(listing) == set(spec.port_signatures()) and all(x["live"] for x in listing.values())
        assert listing["readings_near"]["params"] == ["lat", "lng", "radius_km", "hours"]
        r = client.post("/api/ports/naqi_now", json={"ward_id": "W091"})
        assert r.status_code == 200 and s.Naqi.model_validate(r.json()).value == ports_impl.naqi_now("W091").value
        r = client.post("/api/ports/weather_at", json={"lat": W.lat, "lng": W.lng, "at": clock.iso(clock.now())})
        assert r.status_code == 200 and s.Weather.model_validate(r.json())
        assert client.post("/api/ports/replay_clock", json={}).json()["now"].endswith("Z")
        assert client.post("/api/ports/episode", json={"ward_id": "W091"}).status_code == 200
        assert client.post("/api/ports/nope", json={}).json()["error"]["code"] == "not_found"
        assert client.post("/api/ports/naqi_now", json={}).status_code == 422
        assert client.post("/api/ports/naqi_now", json={"ward_id": "W091", "x": 1}).status_code == 422
        assert client.post("/api/ports/naqi_now", json={"ward_id": "W999"}).status_code == 404
        assert client.post("/api/ports/weather_normalised",
                           json={"ward_id": "W091", "pollutant": "pm25", "hours": 6}).status_code == 200
        assert client.post("/api/ports/weather_normalised",
                           json={"ward_id": "W091", "pollutant": "so2", "hours": 6}).status_code == 404
    finally:
        set_backend(FixtureBackend())


def test_live_forecast_episodes_wind_metrics_endpoints(client, st):
    set_backend(LiveBackend())
    try:
        f = client.get("/api/forecast?kind=ward&id=W091&pollutant=naqi").json()
        s.Forecast.model_validate(f)
        assert f["pollutant"] == "naqi" and f["provenance"]["origin"] == "forecast"
        assert client.get("/api/forecast?kind=station&id=ref-1&pollutant=pm10").status_code == 200
        assert client.get("/api/forecast?kind=ward&id=W091&pollutant=so2").status_code == 404
        assert client.get("/api/forecast?kind=ward&id=W999").status_code == 404
        TypeAdapter(list[s.Episode]).validate_python(client.get("/api/episodes").json())
        wf = client.get("/api/weather/wind-field").json()
        u, v = (s.VelocityRecord.model_validate(x) for x in wf)
        assert len(u.data) == u.header.nx * u.header.ny == 30 and u.header.la1 > u.header.la2
        TypeAdapter(list[s.ModelMetric]).validate_python(client.get("/api/trust/metrics").json())
    finally:
        set_backend(FixtureBackend())
