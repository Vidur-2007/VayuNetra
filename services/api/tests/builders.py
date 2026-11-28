"""Build stores with known data for engine tests."""
from __future__ import annotations

from datetime import datetime, timedelta

from vayunetra_api import geodata
from vayunetra_api import provenance as pv
from vayunetra_api import schemas as s
from vayunetra_api.ingest.openmeteo import cams_cells, grid_cells, grid_station_id
from vayunetra_api.store import Cell, StationMeta, Store, hour_floor

UNITS = {"co": "mg/m3"}


def add_station(st: Store, sid: str, lat: float, lng: float, kind: str = "reference", provider: str = "openaq",
                health: str = "ok") -> StationMeta:
    m = StationMeta(id=sid, name=sid, lat=lat, lng=lng, ward_id=geodata.nearest_ward(lat, lng)[0], kind=kind,
                    provider=provider, is_simulated=kind == "simulated", health=health)
    st.stations[sid] = m
    return m


def add_series(st: Store, sid: str, pollutant: str, values: list[float], end: datetime, origin: str = "observed",
               provider: str = "openaq", quality: float = 0.9, is_simulated: bool = False) -> None:
    """values[-1] is at hour_floor(end); earlier values go back one hour each."""
    end = hour_floor(end)
    for k, v in enumerate(reversed(values)):
        t = end - timedelta(hours=k)
        st.add_reading(s.Reading(station_id=sid, pollutant=pollutant, value=v, unit=UNITS.get(pollutant, "ug/m3"),
                                 provenance=pv.make(origin, provider, "station", observed_at=t, averaging_period="1h",
                                                    quality_score=quality, is_simulated=is_simulated)))


def add_weather(st: Store, end: datetime, hours: int = 72, speed: float = 2.0, direction: float = 80.0,
                blh: float = 600.0) -> None:
    end = hour_floor(end)
    for cell in grid_cells():
        for k in range(hours):
            t = end - timedelta(hours=k)
            st.add_weather(cell, t, s.Weather(temp_c=24, rh=55, wind_speed_ms=speed, wind_dir_deg=direction, pressure_hpa=963,
                                              blh_m=blh, precip_mm=0,
                                              provenance=pv.make("modelled", "open-meteo-weather", "grid-11km",
                                                                 observed_at=t, averaging_period="1h")))


def add_cams(st: Store, end: datetime, hours: int = 48, pm25: float = 30.0, pm10: float = 60.0, no2: float = 20.0) -> None:
    for cell in cams_cells():
        sid = grid_station_id(cell)
        st.stations[sid] = StationMeta(id=sid, name=sid, lat=cell.lat, lng=cell.lng,
                                       ward_id=geodata.nearest_ward(cell.lat, cell.lng)[0], kind="grid",
                                       provider="open-meteo-cams", is_simulated=False)
        for pol, v in (("pm25", pm25), ("pm10", pm10), ("no2", no2)):
            add_series(st, sid, pol, [v] * hours, end, origin="modelled", provider="open-meteo-cams", quality=0.5)


def cell(lat: float, lng: float) -> Cell:
    return Cell(f"{lat:.2f}_{lng:.2f}", lat, lng)
