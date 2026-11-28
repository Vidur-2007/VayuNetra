"""Port functions Part B needs from Part A (master §9.2).

B's `ports.py` imports this module in PORTS_MODE=inproc (after integration); before that B calls the matching
§8.1 HTTP endpoints (PORTS_MODE=http) or its own fixtures (stub). Signatures here are the contract: names,
parameter names and return types must not change. Each function is filled by the task named in its docstring;
until then it raises NotImplementedError. docs/contract-notes/A.md lists which ones are live.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from ..schemas import Episode, Fire, Forecast, ForecastPoint, Hotspot, Naqi, Reading, Weather

GeoJSON = dict[str, Any]


def naqi_now(ward_id: str) -> Naqi:
    """Current ward NAQI. A4."""
    raise NotImplementedError("naqi_now: A4")


def readings_near(lat: float, lng: float, radius_km: float, hours: int) -> list[Reading]:
    """Readings from every station within radius_km over the last `hours`. A2/A5."""
    raise NotImplementedError("readings_near: A2")


def series(station_id: str, pollutant: str, hours: int) -> list[Reading]:
    """Hourly readings for one station and pollutant, oldest first. A2."""
    raise NotImplementedError("series: A2")


def weather_at(lat: float, lng: float, at: datetime) -> Weather:
    """Weather at a place and hour (nearest grid cell, nearest hour). A2."""
    raise NotImplementedError("weather_at: A2")


def wind_history(lat: float, lng: float, hours: int) -> list[Weather]:
    """Hourly weather for the last `hours`, oldest first (B's back-trajectory). A2."""
    raise NotImplementedError("wind_history: A2")


def fires_near(lat: float, lng: float, radius_km: float, hours: int) -> list[Fire]:
    """FIRMS fires within radius_km detected in the last `hours`. A2."""
    raise NotImplementedError("fires_near: A2")


def features_near(lat: float, lng: float, radius_km: float, kinds: list[str]) -> GeoJSON:
    """OSM features of the given kinds within radius_km, as a GeoJSON FeatureCollection. A1."""
    raise NotImplementedError("features_near: A1")


def forecast(kind: str, id: str, pollutant: str) -> Forecast:  # noqa: A002  (name fixed by the contract)
    """p10/p50/p90 forecast for a station or ward. A14."""
    raise NotImplementedError("forecast: A14")


def episode(ward_id: str) -> Episode | None:
    """Episode risk for a ward, or None when no episode is forecast. A15."""
    raise NotImplementedError("episode: A15")


def hotspots() -> list[Hotspot]:
    """Current hotspots. A9."""
    raise NotImplementedError("hotspots: A9")


def ward_series(ward_id: str, pollutant: str, hours: int) -> list[Reading]:
    """Ward-level hourly series (for B's verification). A16."""
    raise NotImplementedError("ward_series: A16")


def weather_normalised(ward_id: str, pollutant: str, hours: int) -> list[ForecastPoint]:
    """Weather-normalised (deweathered) trend for a ward. A16."""
    raise NotImplementedError("weather_normalised: A16")


def replay_clock() -> datetime:
    """Virtual "now": the replay clock while a replay is active, else real UTC now. A6."""
    raise NotImplementedError("replay_clock: A6")


PORT_FUNCTIONS = (naqi_now, readings_near, series, weather_at, wind_history, fires_near, features_near,
                  forecast, episode, hotspots, ward_series, weather_normalised, replay_clock)
