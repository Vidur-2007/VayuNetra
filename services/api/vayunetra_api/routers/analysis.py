"""/api/hotspots, /api/forecast, /api/episodes, /api/events/recent, /api/trust/* (master §8.1). P0: fixtures."""
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Query

from .. import fixtures as fx
from .. import schemas as s
from ..core import clock
from ..core.errors import not_found

router = APIRouter(prefix="/api", tags=["analysis"])


@router.get("/hotspots", response_model=list[s.Hotspot], response_model_exclude_none=True)
def hotspots() -> list[s.Hotspot]:
    return fx.load("hotspots.json")


@router.get("/forecast", response_model=s.Forecast, response_model_exclude_none=True)
def forecast(kind: Literal["station", "ward"], id: str,  # noqa: A002 (query name fixed by the contract)
             pollutant: s.Pollutant | Literal["naqi"] = "pm25", explain: bool = False) -> s.Forecast:
    if kind == "ward":
        known = {f.properties.id for f in fx.load("wards.json").features}
    else:
        known = {st.id for st in fx.load("stations.json")}
    if id not in known:
        raise not_found(f"{kind} {id!r}")
    template = next((f for f in fx.load("forecasts.json") if f.pollutant == pollutant), None)
    if template is None:  # A12 forecasts PM2.5 and PM10 (and NAQI from them); other pollutants have no model
        raise not_found(f"forecast for {pollutant}", {"available": [f.pollutant for f in fx.load("forecasts.json")]})
    return template.model_copy(update={"target": s.ForecastTarget(kind=kind, id=id),
                                       "drivers": template.drivers if explain else None})


@router.get("/episodes", response_model=list[s.Episode], response_model_exclude_none=True)
def episodes() -> list[s.Episode]:
    return fx.load("episodes.json")


@router.get("/events/recent", response_model=list[s.PollutionEvent], response_model_exclude_none=True)
def events_recent(hours: int = Query(24, ge=1, le=168)) -> list[s.PollutionEvent]:
    since = fx.fixture_clock() - timedelta(hours=hours)
    return [e for e in fx.load("events.json") if clock.parse(e.detected_at) > since]


@router.get("/trust/metrics", response_model=list[s.ModelMetric], response_model_exclude_none=True)
def trust_metrics() -> list[s.ModelMetric]:
    return fx.load("metrics.json")


@router.get("/trust/sources", response_model=list[s.SourceStatus], response_model_exclude_none=True)
def trust_sources() -> list[s.SourceStatus]:
    return fx.load("sources.json")
