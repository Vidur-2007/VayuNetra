"""A0.3: every master §8.1 endpoint is served, returns contract-exact JSON, and errors use the ApiError envelope."""
import json

import pytest
from pydantic import TypeAdapter

from vayunetra_api import schemas as s
from vayunetra_api.core import events

from . import spec

# (path with sample query, response schema) for every GET in §8.1 except the SSE stream
GETS = [
    ("/api/health", s.Health),
    ("/api/meta/wards", s.WardCollection),
    ("/api/meta/features?kind=industrial", s.MapFeatureCollection),
    ("/api/air/now?ward_id=W-KKP-03", s.AirNow),
    ("/api/air/now?lat=17.4559&lng=78.4332", s.AirNow),
    ("/api/air/stations", list[s.Station]),
    ("/api/air/series?station_id=st-sanathnagar&pollutant=pm25&hours=24", list[s.Reading]),
    ("/api/air/grid?pollutant=pm25", s.GridCollection),
    ("/api/air/wards", list[s.WardNaqi]),
    ("/api/weather/now?lat=17.44&lng=78.45", s.Weather),
    ("/api/weather/wind-field", list[s.VelocityRecord]),
    ("/api/fires?since_h=24", list[s.Fire]),
    ("/api/hotspots", list[s.Hotspot]),
    ("/api/forecast?kind=ward&id=W-KKP-03&pollutant=pm25", s.Forecast),
    ("/api/episodes", list[s.Episode]),
    ("/api/events/recent?hours=24", list[s.PollutionEvent]),
    ("/api/trust/metrics", list[s.ModelMetric]),
    ("/api/trust/sources", list[s.SourceStatus]),
    ("/api/replay/state", s.ReplayState),
]


def test_every_spec_route_is_served(client):
    # FastAPI >= 0.16x keeps included routers nested in app.routes, so read the served routes from OpenAPI
    paths = client.get("/openapi.json").json()["paths"]
    served = {(m.upper(), p) for p, ops in paths.items() for m in ops}
    missing = spec.data_api_routes() - served
    assert not missing, f"§8.1 routes not served: {sorted(missing)}"
    assert len(spec.data_api_routes()) == 22


def _no_nulls(o, path="$"):
    if o is None:
        raise AssertionError(f"null at {path}")
    if isinstance(o, dict):
        for k, v in o.items():
            _no_nulls(v, f"{path}.{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            _no_nulls(v, f"{path}[{i}]")


@pytest.mark.parametrize("url,schema", GETS, ids=[g[0] for g in GETS])
def test_get_returns_contract_json(client, url, schema):
    r = client.get(url)
    assert r.status_code == 200, r.text
    body = r.json()
    TypeAdapter(schema).validate_python(body)
    _no_nulls(body)
    if isinstance(body, list):
        assert body, f"{url} returned an empty list"


def _assert_api_error(r, status, code):
    assert r.status_code == status, r.text
    s.ApiError.model_validate(r.json())
    assert r.json()["error"]["code"] == code


@pytest.mark.parametrize("url,status,code", [
    ("/api/air/now", 422, "validation_error"),
    ("/api/air/now?ward_id=W-NOPE", 404, "not_found"),
    ("/api/air/now?lat=28.61&lng=77.21", 404, "outside_coverage"),
    ("/api/meta/features?kind=airports", 422, "validation_error"),
    ("/api/meta/features", 422, "validation_error"),
    ("/api/air/series?station_id=nope&pollutant=pm25", 404, "not_found"),
    ("/api/air/series?station_id=st-sanathnagar&pollutant=benzene", 422, "validation_error"),
    ("/api/forecast?kind=ward&id=W-NOPE", 404, "not_found"),
    ("/api/forecast?kind=ward&id=W-KKP-03&pollutant=so2", 404, "not_found"),
    ("/api/forecast?kind=city&id=x", 422, "validation_error"),
    ("/api/nope", 404, "not_found"),
])
def test_errors_use_api_error_envelope(client, url, status, code):
    _assert_api_error(client.get(url), status, code)


def test_air_now_nearest_ward(client):
    r = client.get("/api/air/now?lat=17.4640&lng=78.4260").json()
    assert r["place"]["ward_id"] == "W-KKP-03"


def test_features_filtered_by_kind(client):
    for kind in s.FEATURE_KINDS:
        fc = client.get(f"/api/meta/features?kind={kind}").json()
        assert fc["features"] and all(f["properties"]["kind"] == kind for f in fc["features"])


def test_series_hours_window(client):
    assert len(client.get("/api/air/series?station_id=st-sanathnagar&pollutant=pm25&hours=6").json()) == 6
    assert len(client.get("/api/air/series?station_id=st-sanathnagar&pollutant=pm25&hours=720").json()) == 48
    assert client.get("/api/air/series?station_id=st-sanathnagar&pollutant=no2").json() == []


def test_grid_for_unserved_pollutant_is_empty_collection(client):
    assert client.get("/api/air/grid?pollutant=o3").json() == {"type": "FeatureCollection", "features": []}


def test_time_filters(client):
    assert len(client.get("/api/fires?since_h=24").json()) == 3
    assert len(client.get("/api/fires?since_h=48").json()) == 4
    assert len(client.get("/api/events/recent?hours=24").json()) == 1
    assert len(client.get("/api/events/recent?hours=48").json()) == 2


def test_forecast_retargets_and_explain(client):
    f = client.get("/api/forecast?kind=station&id=st-zoo-park&pollutant=pm10").json()
    assert f["target"] == {"kind": "station", "id": "st-zoo-park"} and f["pollutant"] == "pm10"
    assert "drivers" not in f
    f = client.get("/api/forecast?kind=ward&id=W-CHR-01&pollutant=naqi&explain=true").json()
    assert f["drivers"] and f["pollutant"] == "naqi"


def test_replay_flow(client):
    ticks = []
    off = events.on("replay_tick", ticks.append)
    try:
        assert client.get("/api/replay/state").json() == {"active": False}
        _assert_api_error(client.post("/api/replay/step", json={"hours": 1}), 409, "replay_inactive")
        _assert_api_error(client.post("/api/replay/start", json={"episode_id": "nope"}), 404, "not_found")
        _assert_api_error(client.post("/api/replay/start", json={}), 422, "validation_error")

        st = client.post("/api/replay/start", json={"episode_id": "construction_synthetic"}).json()
        assert st == {"active": True, "episode_id": "construction_synthetic", "clock": "2026-11-10T00:30:00Z", "step_h": 1}
        st = client.post("/api/replay/step", json={"hours": 2}).json()
        assert st["clock"] == "2026-11-10T02:30:00Z" and st["step_h"] == 2
        assert client.get("/api/health").json()["replay"]["clock"] == "2026-11-10T02:30:00Z"
        st = client.post("/api/replay/step", json={"hours": 100}).json()
        assert st["clock"] == "2026-11-11T06:30:00Z" and st["active"]  # clamped at the episode end
        _assert_api_error(client.post("/api/replay/step", json={"hours": 0}), 422, "validation_error")

        assert client.post("/api/replay/stop").json() == {"active": False}
        assert [t.active for t in ticks] == [True, True, True, False]
    finally:
        off()


def test_health(client):
    h = client.get("/api/health").json()
    assert h["ok"] is True and h["mode"] == "fixtures" and h["replay"] == {"active": False}
    assert {"api", "contract", "fixtures"} <= set(h["versions"])


def test_cors_allows_both_frontends(client):
    for origin in ("http://localhost:5173", "http://localhost:5174"):
        r = client.options("/api/health", headers={"Origin": origin, "Access-Control-Request-Method": "GET"})
        assert r.status_code == 200 and r.headers["access-control-allow-origin"] == origin
    r = client.options("/api/health", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in r.headers


def test_post_routes_reject_get(client):
    _assert_api_error(client.get("/api/replay/start"), 405, "method_not_allowed")
    assert json.loads(client.get("/api/trust/sources").content)
