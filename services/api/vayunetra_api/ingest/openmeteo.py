"""Open-Meteo (no key): hourly weather grid and CAMS air-quality grid over Hyderabad.

Past hours are model output (origin 'modelled'); hours after now are 'forecast'. CAMS global is 0.4°, so the grid
is sampled every 0.1° but labelled with its true resolution. Licence CC BY 4.0 (CAMS: Copernicus).
"""
from __future__ import annotations

from datetime import datetime

from .. import provenance as pv
from .. import schemas as s
from ..core import clock
from ..store import Cell, GridValue, Store
from .http import Fetched, fetch

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
WEATHER_VARS = ["temperature_2m", "relative_humidity_2m", "wind_speed_10m", "wind_direction_10m", "surface_pressure",
                "boundary_layer_height", "precipitation"]
AQ_VARS = {"pm2_5": "pm25", "pm10": "pm10", "nitrogen_dioxide": "no2", "sulphur_dioxide": "so2",
           "carbon_monoxide": "co", "ozone": "o3", "ammonia": "nh3", "aerosol_optical_depth": "aod", "dust": "dust"}
AQ_UNITS = {"pm25": "ug/m3", "pm10": "ug/m3", "no2": "ug/m3", "so2": "ug/m3", "co": "mg/m3", "o3": "ug/m3",
            "nh3": "ug/m3", "aod": "1", "dust": "ug/m3"}

GRID_LATS = [17.2, 17.3, 17.4, 17.5, 17.6]
GRID_LNGS = [78.2, 78.3, 78.4, 78.5, 78.6, 78.7]


def grid_cells() -> list[Cell]:
    return [Cell(f"{la:.2f}_{lo:.2f}", la, lo) for la in GRID_LATS for lo in GRID_LNGS]


def _params(cells: list[Cell], hourly: list[str], **extra) -> dict:
    return {"latitude": ",".join(f"{c.lat}" for c in cells), "longitude": ",".join(f"{c.lng}" for c in cells),
            "hourly": ",".join(hourly), "timezone": "GMT", **extra}


def _locations(payload) -> list[dict]:
    return payload if isinstance(payload, list) else [payload]


def _t(s_: str) -> datetime:
    return clock.parse(s_ + ":00Z" if len(s_) == 16 else s_)


def fetch_weather(cells: list[Cell], past_days: int = 3, forecast_days: int = 2) -> Fetched:
    return fetch("open-meteo-weather", "grid", WEATHER_URL,
                 params=_params(cells, WEATHER_VARS, wind_speed_unit="ms", past_days=past_days, forecast_days=forecast_days))


def fetch_cams(cells: list[Cell], past_days: int = 3, forecast_days: int = 5) -> Fetched:
    return fetch("open-meteo-cams", "grid", AQ_URL,
                 params=_params(cells, list(AQ_VARS), past_days=past_days, forecast_days=forecast_days))


def parse_weather(store: Store, cells: list[Cell], f: Fetched, *, origin_override: str | None = None,
                  provider: str = "open-meteo-weather") -> int:
    now, n = f.fetched_at, 0  # forecast vs modelled is judged at fetch time (matters for stale snapshots)
    for cell, loc in zip(cells, _locations(f.payload)):
        h = loc["hourly"]
        for i, ts in enumerate(h["time"]):
            vals = {v: h.get(v, [None] * len(h["time"]))[i] for v in WEATHER_VARS}
            if None in (vals["temperature_2m"], vals["relative_humidity_2m"], vals["wind_speed_10m"], vals["wind_direction_10m"]):
                continue
            t = _t(ts)
            origin = origin_override or ("modelled" if t <= now else "forecast")
            w = s.Weather(temp_c=vals["temperature_2m"], rh=vals["relative_humidity_2m"], wind_speed_ms=vals["wind_speed_10m"],
                          wind_dir_deg=vals["wind_direction_10m"] % 360, pressure_hpa=vals["surface_pressure"],
                          blh_m=vals["boundary_layer_height"], precip_mm=vals["precipitation"],
                          provenance=pv.make(origin, provider, "grid-11km", observed_at=t, averaging_period="1h",
                                             lineage=[f"cell:{cell.id}"], stale=f.stale))
            store.add_weather(cell, t, w)
            n += 1
    return n


def parse_cams(store: Store, cells: list[Cell], f: Fetched, *, origin_override: str | None = None,
               provider: str = "open-meteo-cams") -> int:
    now, n = f.fetched_at, 0  # forecast vs modelled is judged at fetch time (matters for stale snapshots)
    for cell, loc in zip(cells, _locations(f.payload)):
        h = loc["hourly"]
        for api_var, var in AQ_VARS.items():
            series = h.get(api_var)
            if not series:
                continue
            for ts, v in zip(h["time"], series):
                if v is None:
                    continue
                t = _t(ts)
                if var == "co":
                    v = v / 1000  # ug/m3 -> mg/m3
                origin = origin_override or ("modelled" if t <= now else "forecast")
                p = pv.make(origin, provider, "grid-0.4deg", observed_at=t, averaging_period="1h",
                            lineage=[f"cell:{cell.id}", "CAMS global atmospheric composition"], stale=f.stale)
                store.add_cams(cell, var, t, GridValue(round(v, 4 if var in ("co", "aod") else 2), AQ_UNITS[var], p))
                n += 1
    return n
