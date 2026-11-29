"""/api/air/*, /api/weather/*, /api/fires (master §8.1)."""
from fastapi import APIRouter, Query

from .. import schemas as s
from ..backends import backend
from ..core.errors import ApiException

router = APIRouter(prefix="/api", tags=["air"])

Lat = Query(None, ge=-90, le=90)
Lng = Query(None, ge=-180, le=180)


@router.get("/air/now", response_model=s.AirNow, response_model_exclude_none=True)
def air_now(lat: float | None = Lat, lng: float | None = Lng, ward_id: str | None = None) -> s.AirNow:
    if ward_id is None and (lat is None or lng is None):
        raise ApiException(422, "validation_error", "Give ward_id, or both lat and lng.")
    return backend().air_now(ward_id, lat, lng)


@router.get("/air/stations", response_model=list[s.Station], response_model_exclude_none=True)
def stations() -> list[s.Station]:
    return backend().stations()


@router.get("/air/series", response_model=list[s.Reading], response_model_exclude_none=True)
def series(station_id: str, pollutant: s.Pollutant, hours: int = Query(24, ge=1, le=720)) -> list[s.Reading]:
    return backend().series(station_id, pollutant, hours)


@router.get("/air/grid", response_model=s.GridCollection, response_model_exclude_none=True)
def grid(pollutant: s.Pollutant = "pm25") -> s.GridCollection:
    return backend().grid(pollutant)


@router.get("/air/wards", response_model=list[s.WardNaqi], response_model_exclude_none=True)
def air_wards() -> list[s.WardNaqi]:
    return backend().air_wards()


@router.get("/weather/now", response_model=s.Weather, response_model_exclude_none=True)
def weather_now(lat: float = Query(..., ge=-90, le=90), lng: float = Query(..., ge=-180, le=180)) -> s.Weather:
    return backend().weather_now(lat, lng)


@router.get("/weather/wind-field", response_model=list[s.VelocityRecord], response_model_exclude_none=True)
def wind_field() -> list[s.VelocityRecord]:
    return backend().wind_field()


@router.get("/fires", response_model=list[s.Fire], response_model_exclude_none=True)
def fires(since_h: int = Query(24, ge=1, le=168)) -> list[s.Fire]:
    return backend().fires(since_h)


@router.get("/air/placement", tags=["air (additive)"])
def placement(k: int = Query(5, ge=1, le=20)) -> list[dict]:
    """A22, additive: greedy suggestions for the next k sensor sites (population_est coverage within 3 km)."""
    from .. import store
    from ..engines import placement as pl
    return pl.suggest(store.current(), k)
