"""Open-Meteo (no key): hourly weather grid and CAMS air-quality grid over Hyderabad.

Past hours are model output (origin 'modelled'); hours after now are 'forecast'. CAMS global is 0.4°, so the grid
is sampled every 0.1° but labelled with its true resolution. Licence CC BY 4.0 (CAMS: Copernicus).
"""
from __future__ import annotations

from datetime import datetime

from .. import geodata
from .. import provenance as pv
from .. import schemas as s
from ..core import clock
from ..store import Cell, GridValue, StationMeta, Store
from .http import Fetched, fetch

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
WEATHER_VARS = ["temperature_2m", "relative_humidity_2m", "wind_speed_10m", "wind_direction_10m", "surface_pressure",
                "boundary_layer_height", "precipitation"]
AQ_VARS = {"pm2_5": "pm25", "pm10": "pm10", "nitrogen_dioxide": "no2", "sulphur_dioxide": "so2",
           "carbon_monoxide": "co", "ozone": "o3", "ammonia": "nh3", "aerosol_optical_depth": "aod", "dust": "dust"}
AQ_UNITS = {"pm25": "ug/m3", "pm10": "ug/m3", "no2": "ug/m3", "so2": "ug/m3", "co": "mg/m3", "o3": "ug/m3",
            "nh3": "ug/m3", "aod": "1", "dust": "ug/m3"}

GRID_LATS = [17.2, 17.3, 17.4, 17.5, 17.6]           # weather: 0.1 deg (wind field for leaflet-velocity)
GRID_LNGS = [78.2, 78.3, 78.4, 78.5, 78.6, 78.7]
CAMS_LATS = [17.28, 17.43, 17.58]                     # CAMS global is 0.4 deg: a 3x3 sample covers the city
CAMS_LNGS = [78.28, 78.44, 78.60]
POLLUTANT_VARS = {"pm25", "pm10", "no2", "so2", "co", "o3", "nh3"}


def grid_cells() -> list[Cell]:
    return [Cell(f"{la:.2f}_{lo:.2f}", la, lo) for la in GRID_LATS for lo in GRID_LNGS]


def cams_cells() -> list[Cell]:
    return [Cell(f"{la:.2f}_{lo:.2f}", la, lo) for la in CAMS_LATS for lo in CAMS_LNGS]


def grid_station_id(cell: Cell) -> str:
    return f"cams-{cell.id}"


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


def fetch_cams(cells: list[Cell] | None = None, past_days: int = 3, forecast_days: int = 5) -> Fetched:
    cells = cells or cams_cells()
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
    """CAMS values go to the grid store (incl. forecast hours, AOD, dust). Each cell is also a `kind='grid'` station
    whose past-hour pollutant values are modelled Readings, so NAQI and series work where no ground station exists."""
    now, n = f.fetched_at, 0  # forecast vs modelled is judged at fetch time (matters for stale snapshots)
    for cell, loc in zip(cells, _locations(f.payload)):
        h = loc["hourly"]
        sid = grid_station_id(cell)
        store.upsert_station(StationMeta(id=sid, name=f"CAMS grid {cell.lat:.2f}N {cell.lng:.2f}E", lat=cell.lat,
                                         lng=cell.lng, ward_id=geodata.nearest_ward(cell.lat, cell.lng)[0], kind="grid",
                                         provider=provider, is_simulated=False))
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
                value = round(v, 4 if var in ("co", "aod") else 2)
                store.add_cams(cell, var, t, GridValue(value, AQ_UNITS[var], p))
                if var in POLLUTANT_VARS and t <= now:
                    store.add_reading(s.Reading(station_id=sid, pollutant=var, value=value, unit=AQ_UNITS[var], provenance=p))
                n += 1
    return n
