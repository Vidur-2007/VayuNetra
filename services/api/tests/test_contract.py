"""A0.3: every fixture validates against the contract, and the Pydantic models match master spec §7.3 field for field."""
import json

import pytest

from vayunetra_api import fixtures as fx
from vayunetra_api import schemas as s
from vayunetra_api.core.config import FIXTURES_DIR
from vayunetra_api.engines import naqi

from . import spec

# §7 interfaces A returns -> our model
MODELS = {
    "Uncertainty": s.Uncertainty, "Provenance": s.Provenance, "Ward": s.Ward, "Station": s.Station, "Reading": s.Reading,
    "Naqi": s.Naqi, "Weather": s.Weather, "AirNow": s.AirNow, "Fire": s.Fire, "Hotspot": s.Hotspot,
    "ForecastPoint": s.ForecastPoint, "Forecast": s.Forecast, "Episode": s.Episode, "PollutionEvent": s.PollutionEvent,
    "ModelMetric": s.ModelMetric, "SourceStatus": s.SourceStatus, "ReplayState": s.ReplayState, "ApiError": s.ApiError,
}


@pytest.mark.parametrize("name", sorted(MODELS))
def test_model_fields_match_master_spec(name):
    ts = spec.interfaces()[name]
    model = MODELS[name]
    ours = {f: (not info.is_required()) for f, info in model.model_fields.items()}
    assert set(ours) == set(ts), f"{name}: fields differ from §7.3 — extra {set(ours) - set(ts)}, missing {set(ts) - set(ours)}"
    for field, optional in ts.items():
        assert ours[field] == optional, f"{name}.{field}: optional={ours[field]} in code, {optional} in §7.3"


def test_nested_shapes_match_master_spec():
    t = spec.text()
    assert "place: { ward_id: string; name: string; lat: number; lng: number }" in t
    assert set(s.Place.model_fields) == {"ward_id", "name", "lat", "lng"}
    assert "factors: { name: string; value: number; weight: number }[]" in t
    assert set(s.HotspotFactor.model_fields) == {"name", "value", "weight"}
    assert "sensitive_sites: { kind: 'school' | 'hospital'; name: string }[]" in t
    assert "target: { kind: 'station' | 'ward'; id: string }" in t
    assert "drivers?: { feature: string; impact: number }[]" in t
    assert "baseline?: { name: string; value: number }" in t
    assert "error: { code: string; message: string; detail?: unknown }" in t


def test_every_fixture_file_has_a_schema():
    on_disk = {p.name for p in FIXTURES_DIR.glob("*.json")}
    assert on_disk == set(fx.FIXTURES), f"unregistered {on_disk - set(fx.FIXTURES)}, missing {set(fx.FIXTURES) - on_disk}"


@pytest.mark.parametrize("name", sorted(fx.FIXTURES))
def test_fixture_validates(name):
    fx.clear_cache()
    assert fx.load(name) is not None


def _walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


def _provenances(raw):
    return [d for d in _walk(raw) if {"origin", "provider", "is_simulated", "generated_at", "resolution"} <= d.keys()]


@pytest.mark.parametrize("name", sorted(set(fx.FIXTURES) - {"meta.json", "wards.json", "features.json", "wind_field.json",
                                                            "events.json", "metrics.json", "sources.json"}))
def test_fixture_provenance_is_labelled_and_honest(name):
    provs = _provenances(fx.read_raw(name))
    assert provs, f"{name} has no provenance"
    for p in provs:
        assert p["lineage"] == [f"fixture:{name}"], f"{name}: fixture provenance must carry lineage fixture:{name}"
        if p["origin"] == "simulated" or p["provider"] == "sensor-sim":
            assert p["is_simulated"] is True


def test_no_nulls_in_fixtures():
    """TS optional fields are absent, never null."""
    for name in fx.FIXTURES:
        assert "null" not in json.dumps(fx.read_raw(name)), f"{name} contains null"


def test_naqi_objects_are_consistent_with_engine():
    for name in ("stations.json", "air_now.json", "air_wards.json"):
        for d in _walk(fx.read_raw(name)):
            if {"value", "band", "dominant", "sub_indices"} <= d.keys():
                assert d["band"] == naqi.band(d["value"])
                assert d["value"] == max(d["sub_indices"].values())
                assert d["sub_indices"][d["dominant"]] == d["value"]
                has_pm = "pm25" in d["sub_indices"] or "pm10" in d["sub_indices"]
                assert d["sufficient"] == (len(d["sub_indices"]) >= 3 and has_pm)


def test_references_resolve():
    ward_ids = {f.properties.id for f in fx.load("wards.json").features}
    stations = fx.load("stations.json")
    station_ids = {st.id for st in stations}
    assert all(st.ward_id in ward_ids for st in stations)
    assert all(st.is_simulated == (st.kind == "simulated") for st in stations)
    assert {a.place.ward_id for a in fx.load("air_now.json")} == ward_ids
    assert {w.ward_id for w in fx.load("air_wards.json")} == ward_ids
    assert set(fx.load("series.json")) == station_ids
    for e in fx.load("events.json"):
        assert e.ward_id in ward_ids and set(e.station_ids) <= station_ids
    for h in fx.load("hotspots.json"):
        assert set(h.ward_ids) <= ward_ids
    assert all(ep.ward_id in ward_ids for ep in fx.load("episodes.json"))


def test_geometry_sanity():
    for f in fx.load("wards.json").features:
        ring = f.geometry.coordinates[0]
        assert ring[0] == ring[-1] and len(ring) >= 4
        lng, lat = f.properties.centroid
        assert 78.0 < lng < 79.0 and 17.0 < lat < 18.0, "centroid must be [lng, lat]"
    for h in fx.load("hotspots.json"):
        assert h.polygon.coordinates[0][0] == h.polygon.coordinates[0][-1]
        assert 78.0 < h.centroid[0] < 79.0


def test_forecast_quantiles_ordered():
    for f in fx.load("forecasts.json"):
        assert f.points
        for p in f.points:
            assert p.p10 <= p.p50 <= p.p90


def test_wind_field_shape():
    u, v = fx.load("wind_field.json")
    assert (u.header.parameterNumber, v.header.parameterNumber) == (2, 3)
    for rec in (u, v):
        assert len(rec.data) == rec.header.nx * rec.header.ny


def test_series_hourly_and_ordered():
    for by_pol in fx.load("series.json").values():
        for readings in by_pol.values():
            times = [r.provenance.observed_at for r in readings]
            assert times == sorted(times) and len(set(times)) == len(times)
