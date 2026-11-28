"""A1: geo layer from data/geo (GHMC wards + pre-fetched OSM features). Loaded once, read-only.

Population: GHMC ward polygons carry no population. `population_est` is the GHMC Census-2011 total split equally
across the corporation's 150 wards (the 2016 delimitation targets roughly equal ward populations). It is an
estimate used only as an exposure weight in hotspots, never served as `Ward.population`.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache

from . import geo
from . import schemas as s
from .core.config import GEO_DIR

GHMC_POPULATION_2011 = 6_809_970
GHMC_WARD_COUNT = 150
POP_PER_WARD_EST = GHMC_POPULATION_2011 / GHMC_WARD_COUNT
WARD_SNAP_KM = 3.0  # points just outside every polygon (gaps, edges) snap to the nearest centroid within this


@dataclass(frozen=True)
class WardGeo:
    id: str
    name: str
    lng: float
    lat: float
    geometry: dict
    bbox: tuple[float, float, float, float]
    area_km2: float

    @property
    def density_est(self) -> float:
        return POP_PER_WARD_EST / max(self.area_km2, 0.1)


@lru_cache(maxsize=1)
def ward_collection() -> s.WardCollection:
    return s.WardCollection.model_validate(json.loads((GEO_DIR / "wards.geojson").read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def wards() -> dict[str, WardGeo]:
    out = {}
    for f in json.loads((GEO_DIR / "wards.geojson").read_text(encoding="utf-8"))["features"]:
        p, g = f["properties"], f["geometry"]
        out[p["id"]] = WardGeo(p["id"], p["name"], p["centroid"][0], p["centroid"][1], g, geo.bbox(g), geo.area_km2(g))
    return out


def ward(ward_id: str) -> WardGeo | None:
    return wards().get(ward_id)


def city_bbox() -> tuple[float, float, float, float]:
    b = [w.bbox for w in wards().values()]
    return min(x[0] for x in b), min(x[1] for x in b), max(x[2] for x in b), max(x[3] for x in b)


def ward_for_point(lat: float, lng: float, snap_km: float = WARD_SNAP_KM) -> str | None:
    """Ward containing the point; else the nearest ward centroid within snap_km; else None."""
    for w in wards().values():
        x0, y0, x1, y1 = w.bbox
        if x0 <= lng <= x1 and y0 <= lat <= y1 and geo.point_in_geometry(lng, lat, w.geometry):
            return w.id
    best = nearest_ward(lat, lng)
    return best[0] if best[1] <= snap_km else None


def nearest_ward(lat: float, lng: float) -> tuple[str, float]:
    """(ward_id, km to its centroid)."""
    w = min(wards().values(), key=lambda w: geo.haversine_km(lat, lng, w.lat, w.lng))
    return w.id, geo.haversine_km(lat, lng, w.lat, w.lng)


@lru_cache(maxsize=None)
def features(kind: str) -> s.MapFeatureCollection:
    if kind not in s.FEATURE_KINDS:
        raise ValueError(f"unknown feature kind {kind!r}")
    path = GEO_DIR / "features" / f"{kind}.geojson"
    return s.MapFeatureCollection.model_validate(json.loads(path.read_text(encoding="utf-8")))


@lru_cache(maxsize=None)
def _feature_index(kind: str) -> list[tuple[tuple[float, float, float, float], s.MapFeature, dict]]:
    out = []
    for f in features(kind).features:
        g = f.geometry.model_dump()
        out.append((geo.bbox(g), f, g))
    return out


def features_near(lat: float, lng: float, radius_km: float, kinds: list[str]) -> s.MapFeatureCollection:
    """Features of the given kinds within radius_km of a point (bbox prefilter, then exact distance)."""
    dlng, dlat = geo.km_to_deg(radius_km, lat)
    hits = []
    for kind in kinds:
        for (x0, y0, x1, y1), f, g in _feature_index(kind):
            if x1 < lng - dlng or x0 > lng + dlng or y1 < lat - dlat or y0 > lat + dlat:
                continue
            if geo.distance_km(lat, lng, g) <= radius_km:
                hits.append(f)
    return s.MapFeatureCollection(type="FeatureCollection", features=hits)


def sensitive_sites_near(lat: float, lng: float, radius_km: float, limit: int = 5) -> list[s.SensitiveSite]:
    """Named schools and hospitals within radius_km, nearest first."""
    found = []
    for kind in ("school", "hospital"):
        for f in features_near(lat, lng, radius_km, [kind]).features:
            if f.properties.name:
                found.append((geo.distance_km(lat, lng, f.geometry.model_dump()), kind, f.properties.name))
    found.sort()
    return [s.SensitiveSite(kind=k, name=n) for _, k, n in found[:limit]]
