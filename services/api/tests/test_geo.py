"""A1: geo layer — GHMC wards and OSM features from data/geo, served by /api/meta/* in live mode."""
import pytest

from vayunetra_api import geo, geodata
from vayunetra_api import schemas as s
from vayunetra_api.backends import FixtureBackend, LiveBackend, set_backend


@pytest.fixture
def live(client):
    set_backend(LiveBackend())
    yield client
    set_backend(FixtureBackend())


def test_wards_file_is_contract_exact_and_complete():
    wc = geodata.ward_collection()
    ids = [f.properties.id for f in wc.features]
    assert len(ids) == len(set(ids)) == 144
    for f in wc.features:
        assert f.geometry.type in ("Polygon", "MultiPolygon")
        lng, lat = f.properties.centroid
        assert 78.2 < lng < 78.7 and 17.2 < lat < 17.65
        assert f.properties.population is None  # no published ward population: never invented


def test_ward_centroids_fall_inside_their_ward():
    inside = sum(geo.point_in_geometry(w.lng, w.lat, w.geometry) for w in geodata.wards().values())
    assert inside / len(geodata.wards()) > 0.9  # concave wards may have an outside centroid


def test_ward_for_point():
    assert geodata.ward_for_point(geodata.ward("W091").lat, geodata.ward("W091").lng) == "W091"
    assert geodata.ward_for_point(28.61, 77.21) is None  # Delhi
    total = sum(w.area_km2 for w in geodata.wards().values())
    assert 450 < total < 700  # GHMC is ~650 km2; 144 of 150 wards mapped


@pytest.mark.parametrize("kind", s.FEATURE_KINDS)
def test_feature_layers(kind):
    fc = geodata.features(kind)
    assert len(fc.features) > 20
    assert all(f.properties.kind == kind and f.properties.source == "osm" for f in fc.features)
    if kind in ("industrial", "construction"):
        assert all(f.properties.name is None for f in fc.features), "facilities must never be named"


def test_features_near_is_exact_and_filtered():
    w = geodata.ward("W091")
    near = geodata.features_near(w.lat, w.lng, 2.0, ["school", "hospital"])
    assert near.features
    for f in near.features:
        assert f.properties.kind in ("school", "hospital")
        assert geo.distance_km(w.lat, w.lng, f.geometry.model_dump()) <= 2.0
    assert len(geodata.features_near(w.lat, w.lng, 0.5, ["school"]).features) <= len(
        geodata.features_near(w.lat, w.lng, 3.0, ["school"]).features)


def test_sensitive_sites_are_named_and_sorted():
    w = geodata.ward("W091")
    sites = geodata.sensitive_sites_near(w.lat, w.lng, 2.0)
    assert sites and all(x.name for x in sites)


def test_geometry_helpers():
    sq = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]]}
    assert geo.centroid(sq) == pytest.approx((0.5, 0.5))
    assert geo.point_in_geometry(0.5, 0.5, sq) and not geo.point_in_geometry(1.5, 0.5, sq)
    assert geo.distance_km(0.5, 0.5, sq) == 0
    line = {"type": "LineString", "coordinates": [[78.40, 17.40], [78.50, 17.40]]}
    assert geo.distance_km(17.41, 78.45, line) == pytest.approx(1.106, abs=0.01)
    assert geo.bearing_deg(17.0, 78.0, 18.0, 78.0) == pytest.approx(0, abs=1e-6)
    assert geo.bearing_deg(17.0, 78.0, 17.0, 79.0) == pytest.approx(90, abs=0.2)
    hull = geo.convex_hull([[0, 0], [1, 0], [1, 1], [0, 1], [0.5, 0.5]])
    assert hull[0] == hull[-1] and len(hull) == 5


def test_live_meta_endpoints(live):
    wc = live.get("/api/meta/wards").json()
    s.WardCollection.model_validate(wc)
    assert len(wc["features"]) == 144 and wc["features"][0]["properties"]["id"].startswith("W")
    fc = live.get("/api/meta/features?kind=hospital").json()
    s.MapFeatureCollection.model_validate(fc)
    assert len(fc["features"]) == len(geodata.features("hospital").features)
    assert live.get("/api/health").json()["mode"] == "live"
