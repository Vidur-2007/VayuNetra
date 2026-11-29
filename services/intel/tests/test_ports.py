"""Ports (master §4.1/§9.2): signatures, stub adapter, http adapter against a mocked A, inproc adapter."""
import inspect
import json
import types
from datetime import datetime, timezone

import httpx
import pytest

from vayunetra_intel import ports
from vayunetra_intel import schemas as S
from vayunetra_intel.config import FIXTURES_DIR, get_settings

KKP = (17.4849, 78.4138)

# master §9.2 parameter names
SPEC_9_2 = {
    "naqi_now": ["ward_id"], "readings_near": ["lat", "lng", "radius_km", "hours"],
    "series": ["station_id", "pollutant", "hours"], "weather_at": ["lat", "lng", "at"],
    "wind_history": ["lat", "lng", "hours"], "fires_near": ["lat", "lng", "radius_km", "hours"],
    "features_near": ["lat", "lng", "radius_km", "kinds"], "forecast": ["kind", "id", "pollutant"],
    "episode": ["ward_id"], "hotspots": [], "ward_series": ["ward_id", "pollutant", "hours"],
    "weather_normalised": ["ward_id", "pollutant", "hours"], "replay_clock": [],
}


def test_module_functions_match_master_9_2():
    assert set(ports.PORT_FUNCTIONS) == set(SPEC_9_2)
    for name, params in SPEC_9_2.items():
        assert list(inspect.signature(getattr(ports, name)).parameters) == params, name
        for cls in (ports.StubPorts, ports.HttpPorts, ports.InprocPorts):
            assert list(inspect.signature(getattr(cls, name)).parameters)[1:] == params, (cls.__name__, name)


def test_default_mode_is_stub():
    ports.set_ports(None)
    assert get_settings().ports_mode == "stub"
    assert ports.get_ports().mode == "stub"


def test_stub_every_port_returns_contract_models():
    p = ports.StubPorts()
    clock = p.replay_clock()
    assert clock == datetime(2025, 10, 20, 16, 30, tzinfo=timezone.utc)
    assert isinstance(p.naqi_now("kukatpally"), S.Naqi)
    near = p.readings_near(*KKP, 5, 6)
    assert near and all(isinstance(r, S.Reading) for r in near)
    assert {r.station_id for r in near} == {"ls_kukatpally_01", "ls_kukatpally_02", "sanathnagar_tspcb",
                                             "ls_sanathnagar_03"}
    assert p.readings_near(*KKP, 0.5, 6) == []
    s = p.series("sanathnagar_tspcb", "pm25", 12)
    assert len(s) == 13 and all(r.pollutant == "pm25" for r in s)
    assert isinstance(p.weather_at(*KKP, clock), S.Weather)
    assert len(p.wind_history(*KKP, 6)) == 6
    assert p.fires_near(*KKP, 25, 24) == []                   # the only fire is ~50 km away
    assert len(p.fires_near(*KKP, 100, 24)) == 1
    fc = p.features_near(*KKP, 2, ["construction"])
    assert fc.type == "FeatureCollection" and len(fc.features) == 2
    f = p.forecast("ward", "kukatpally", "pm25")
    assert len(f.points) == 24 and all(pt.p10 <= pt.p50 <= pt.p90 for pt in f.points)
    assert p.episode("kukatpally").graded_stage == "II"
    assert p.episode("nowhere") is None
    assert len(p.hotspots()) == 1
    assert p.ward_series("malkajgiri", "pm25", 24)
    assert p.weather_normalised("malkajgiri", "pm25", 24)


def test_module_level_functions_use_selected_adapter():
    ports.set_ports(None)
    assert isinstance(ports.naqi_now("kukatpally"), S.Naqi)
    assert ports.replay_clock().year == 2025


# ---------- http adapter against a mocked A (§8.1 shapes, served from B's own fixtures)
def _fx(name):
    return json.loads((FIXTURES_DIR / "ports" / f"{name}.json").read_text(encoding="utf-8"))


def _fake_a(request: httpx.Request) -> httpx.Response:
    path, q = request.url.path.removeprefix("/api"), request.url.params
    if path == "/air/now":
        return httpx.Response(200, json={"naqi": _fx("naqi_now")["_default"]})
    if path == "/air/stations":
        return httpx.Response(200, json=_fx("stations"))
    if path == "/air/series":
        rows = [r for r in _fx("series") if r["station_id"] == q["station_id"] and r["pollutant"] == q["pollutant"]]
        return httpx.Response(200, json=rows[-int(q["hours"]):])
    if path == "/weather/now":
        return httpx.Response(200, json=_fx("weather_at"))
    if path == "/fires":
        return httpx.Response(200, json=_fx("fires_near"))
    if path == "/meta/features":
        feats = [f for f in _fx("features_near")["features"] if f["properties"]["kind"] == q["kind"]]
        for f in feats:
            f["properties"].pop("kind")
        return httpx.Response(200, json={"type": "FeatureCollection", "features": feats})
    if path == "/forecast":
        return httpx.Response(200, json=_fx("forecast"))
    if path == "/episodes":
        return httpx.Response(200, json=list(_fx("episode").values()))
    if path == "/hotspots":
        return httpx.Response(200, json=_fx("hotspots"))
    if path == "/replay/state":
        return httpx.Response(200, json={"active": True, "episode_id": "diwali_2025", "clock": "2025-10-20T16:30:00Z"})
    return httpx.Response(404, json={"error": {"code": "not_found", "message": path}})


@pytest.fixture
def http_ports():
    return ports.HttpPorts("http://a.test/api", client=httpx.Client(transport=httpx.MockTransport(_fake_a)))


def test_http_adapter_maps_onto_a_endpoints(http_ports):
    p = http_ports
    assert p.naqi_now("kukatpally").dominant == "pm25"
    near = p.readings_near(*KKP, 5, 6)
    assert near and {r.station_id for r in near} >= {"ls_kukatpally_01", "sanathnagar_tspcb"}
    assert len(p.series("sanathnagar_tspcb", "pm25", 6)) == 6
    assert isinstance(p.weather_at(*KKP, datetime.now(timezone.utc)), S.Weather)
    assert len(p.wind_history(*KKP, 6)) == 1                  # A has no /weather/history yet → current only
    assert p.fires_near(*KKP, 25, 24) == []
    fc = p.features_near(*KKP, 2, ["construction", "school"])
    assert {f.properties["kind"] for f in fc.features} == {"construction", "school"}
    assert p.forecast("ward", "kukatpally", "pm25").points
    assert p.episode("kukatpally").probability == 0.82 and p.episode("x") is None
    assert len(p.hotspots()) == 1
    assert p.ward_series("kukatpally", "pm25", 6)
    assert p.replay_clock().year == 2025
    with pytest.raises(ports.PortError):
        p.weather_normalised("kukatpally", "pm25", 24)        # A16 not available → clear PortError


def test_http_adapter_unreachable_raises_port_error():
    def boom(request):
        raise httpx.ConnectError("refused", request=request)
    p = ports.HttpPorts("http://a.test/api", client=httpx.Client(transport=httpx.MockTransport(boom)))
    with pytest.raises(ports.PortError, match="unreachable"):
        p.naqi_now("kukatpally")


def test_http_adapter_rejects_contract_drift():
    bad = httpx.MockTransport(lambda r: httpx.Response(200, json={"naqi": {"value": 1}}))
    p = ports.HttpPorts("http://a.test/api", client=httpx.Client(transport=bad))
    with pytest.raises(Exception):
        p.naqi_now("kukatpally")


# ---------- inproc adapter
def test_inproc_without_part_a_raises_clear_error():
    with pytest.raises(ports.PortError, match="after integration"):
        ports.InprocPorts()


def test_inproc_converts_a_results_and_reports_unimplemented():
    stub = ports.StubPorts()
    fake = types.SimpleNamespace(
        naqi_now=lambda w: stub.naqi_now(w).model_dump(mode="json"),     # A may return dicts …
        hotspots=lambda: stub.hotspots(),                                # … or pydantic models
        episode=lambda w: None,
        replay_clock=lambda: "2025-10-20T16:30:00Z",
        forecast=lambda *a: (_ for _ in ()).throw(NotImplementedError()),
    )
    p = ports.InprocPorts(module=fake)
    assert isinstance(p.naqi_now("kukatpally"), S.Naqi)
    assert isinstance(p.hotspots()[0], S.Hotspot)
    assert p.episode("kukatpally") is None
    assert p.replay_clock().year == 2025
    with pytest.raises(ports.PortError, match="not implemented"):
        p.forecast("ward", "kukatpally", "pm25")


def test_set_ports_overrides_and_resets(http_ports):
    ports.set_ports(http_ports)
    try:
        assert ports.get_ports() is http_ports
    finally:
        ports.set_ports(None)
    assert ports.get_ports().mode == "stub"


def test_haversine():
    assert ports.haversine_km(17.4849, 78.4138, 17.4560, 78.4430) == pytest.approx(4.4, abs=0.2)


# ---------- A's additive /api/ports/{name} (preferred in http mode)
def _fake_a_ports(request: httpx.Request) -> httpx.Response:
    path = request.url.path.removeprefix("/api")
    if path == "/ports" and request.method == "GET":
        return httpx.Response(200, json=[{"name": n, "params": [], "live": n != "weather_normalised"}
                                         for n in ports.PORT_FUNCTIONS])
    if path.startswith("/ports/"):
        name = path.split("/")[-1]
        body = json.loads(request.content or b"{}")
        stub = ports.StubPorts()
        if name == "replay_clock":
            return httpx.Response(200, json={"now": "2025-10-20T16:30:00Z"})
        if name == "weather_at":
            body["at"] = ports.parse_dt(body["at"])
        out = getattr(stub, name)(**body)
        dump = [o.model_dump(mode="json") for o in out] if isinstance(out, list) else \
            (out.model_dump(mode="json") if out is not None else None)
        return httpx.Response(200, json=dump)
    return httpx.Response(404, json={"error": {"code": "not_found", "message": path}})


def test_http_adapter_prefers_a_ports_endpoint():
    seen = []

    def handler(request):
        seen.append((request.method, request.url.path))
        return _fake_a_ports(request)

    p = ports.HttpPorts("http://a.test/api", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert "naqi_now" in p.live_ports() and "weather_normalised" not in p.live_ports()
    assert p.naqi_now("kukatpally").dominant == "pm25"
    assert len(p.wind_history(*KKP, 6)) == 6                   # full history, not the §8.1 fallback
    assert isinstance(p.weather_at(*KKP, datetime(2025, 10, 20, 16, tzinfo=timezone.utc)), S.Weather)
    assert p.episode("nowhere") is None and p.replay_clock().year == 2025
    assert len(p.features_near(*KKP, 2, ["construction"]).features) == 2
    assert ("POST", "/api/ports/naqi_now") in seen
    with pytest.raises(ports.PortError):
        p.weather_normalised("kukatpally", "pm25", 24)          # not live → §8.1 fallback → A has no endpoint
