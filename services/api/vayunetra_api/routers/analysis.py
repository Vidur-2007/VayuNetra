"""/api/hotspots, /api/forecast, /api/episodes, /api/events/recent, /api/trust/* (master §8.1)."""
from typing import Literal

from fastapi import APIRouter, Query

from .. import schemas as s
from ..backends import backend

router = APIRouter(prefix="/api", tags=["analysis"])


@router.get("/hotspots", response_model=list[s.Hotspot], response_model_exclude_none=True)
def hotspots() -> list[s.Hotspot]:
    return backend().hotspots()


@router.get("/forecast", response_model=s.Forecast, response_model_exclude_none=True)
def forecast(kind: Literal["station", "ward"], id: str,  # noqa: A002 (query name fixed by the contract)
             pollutant: s.Pollutant | Literal["naqi"] = "pm25", explain: bool = False) -> s.Forecast:
    return backend().forecast(kind, id, pollutant, explain)


@router.get("/episodes", response_model=list[s.Episode], response_model_exclude_none=True)
def episodes() -> list[s.Episode]:
    return backend().episodes()


@router.get("/events/recent", response_model=list[s.PollutionEvent], response_model_exclude_none=True)
def events_recent(hours: int = Query(24, ge=1, le=168)) -> list[s.PollutionEvent]:
    return backend().events_recent(hours)


@router.get("/trust/metrics", response_model=list[s.ModelMetric], response_model_exclude_none=True)
def trust_metrics() -> list[s.ModelMetric]:
    return backend().metrics()


@router.get("/trust/sources", response_model=list[s.SourceStatus], response_model_exclude_none=True)
def trust_sources() -> list[s.SourceStatus]:
    return backend().sources()
