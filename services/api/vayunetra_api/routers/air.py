"""/api/air/*, /api/weather/*, /api/fires (master §8.1). P0: served from data/fixtures."""
from datetime import timedelta

from fastapi import APIRouter, Query

from .. import fixtures as fx
from .. import schemas as s
from ..core import clock
from ..core.errors import ApiException, not_found
from ..geo import haversine_km

router = APIRouter(prefix="/api", tags=["air"])

MAX_WARD_DISTANCE_KM = 25.0  # beyond this from every ward centroid the place is outside coverage

Lat = Query(None, ge=-90, le=90)
Lng = Query(None, ge=-180, le=180)


def _air_now_by_ward() -> dict[str, s.AirNow]:
    return {a.place.ward_id: a for a in fx.load("air_now.json")}


def nearest_ward_id(lat: float, lng: float) -> str:
    wards: s.WardCollection = fx.load("wards.json")
    best = min(wards.features, key=lambda f: haversine_km(lat, lng, f.properties.centroid[1], f.properties.centroid[0]))
    c = best.properties.centroid
    if haversine_km(lat, lng, c[1], c[0]) > MAX_WARD_DISTANCE_KM:
        raise ApiException(404, "outside_coverage", "This place is outside the area VayuNetra covers (Hyderabad).",
                           {"lat": lat, "lng": lng})
    return best.properties.id


@router.get("/air/now", response_model=s.AirNow, response_model_exclude_none=True)
def air_now(lat: float | None = Lat, lng: float | None = Lng, ward_id: str | None = None) -> s.AirNow:
    by_ward = _air_now_by_ward()
    if ward_id is not None:
        if ward_id not in by_ward:
            raise not_found(f"ward {ward_id!r}")
        return by_ward[ward_id]
    if lat is None or lng is None:
        raise ApiException(422, "validation_error", "Give ward_id, or both lat and lng.")
    return by_ward[nearest_ward_id(lat, lng)]


@router.get("/air/stations", response_model=list[s.Station], response_model_exclude_none=True)
def stations() -> list[s.Station]:
    return fx.load("stations.json")


@router.get("/air/series", response_model=list[s.Reading], response_model_exclude_none=True)
def series(station_id: str, pollutant: s.Pollutant, hours: int = Query(24, ge=1, le=720)) -> list[s.Reading]:
    if station_id not in {st.id for st in fx.load("stations.json")}:
        raise not_found(f"station {station_id!r}")
    readings: list[s.Reading] = fx.load("series.json").get(station_id, {}).get(pollutant, [])
    since = fx.fixture_clock() - timedelta(hours=hours)
    return [r for r in readings if clock.parse(r.provenance.observed_at) > since]


@router.get("/air/grid", response_model=s.GridCollection, response_model_exclude_none=True)
def grid(pollutant: s.Pollutant = "pm25") -> s.GridCollection:
    return fx.load("grid.json").get(pollutant) or s.GridCollection(type="FeatureCollection", features=[])


@router.get("/air/wards", response_model=list[s.WardNaqi], response_model_exclude_none=True)
def air_wards() -> list[s.WardNaqi]:
    return fx.load("air_wards.json")


@router.get("/weather/now", response_model=s.Weather, response_model_exclude_none=True)
def weather_now(lat: float = Query(..., ge=-90, le=90), lng: float = Query(..., ge=-180, le=180)) -> s.Weather:
    nearest_ward_id(lat, lng)  # coverage check
    return fx.load("weather_now.json")


@router.get("/weather/wind-field", response_model=list[s.VelocityRecord], response_model_exclude_none=True)
def wind_field() -> list[s.VelocityRecord]:
    return fx.load("wind_field.json")


@router.get("/fires", response_model=list[s.Fire], response_model_exclude_none=True)
def fires(since_h: int = Query(24, ge=1, le=168)) -> list[s.Fire]:
    since = fx.fixture_clock() - timedelta(hours=since_h)
    return [f for f in fx.load("fires.json") if clock.parse(f.detected_at) > since]
