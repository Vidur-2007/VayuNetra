"""A17: wind field for leaflet-velocity from the 0.1 deg weather grid (Open-Meteo, or the replay archive).
Output: [U, V] records, GRIB2-style headers, rows north -> south, columns west -> east."""
from __future__ import annotations

import math
from datetime import datetime, timedelta

from .. import schemas as s
from ..core import clock
from ..ingest.openmeteo import GRID_LATS, GRID_LNGS
from ..store import Store, hour_floor


def wind_field(st: Store, at: datetime | None = None) -> list[s.VelocityRecord] | None:
    at = hour_floor(at or clock.now())
    lats = sorted(GRID_LATS, reverse=True)
    lngs = sorted(GRID_LNGS)
    u, v = [], []
    found = 0
    for la in lats:
        for lo in lngs:
            ts = st.weather.get(f"{la:.2f}_{lo:.2f}")
            hit = ts.at_or_before(at, timedelta(hours=3)) if ts else None
            if hit:
                w = hit[1]
                rad = math.radians(w.wind_dir_deg)                    # direction the wind blows FROM
                u.append(round(-w.wind_speed_ms * math.sin(rad), 2))
                v.append(round(-w.wind_speed_ms * math.cos(rad), 2))
                found += 1
            else:
                u.append(0.0)
                v.append(0.0)
    if not found:
        return None
    dx = round(lngs[1] - lngs[0], 4)
    dy = round(lats[0] - lats[1], 4)

    def rec(num: int, name: str, data: list[float]) -> s.VelocityRecord:
        return s.VelocityRecord(header=s.VelocityHeader(
            parameterCategory=2, parameterNumber=num, parameterNumberName=name, parameterUnit="m.s-1",
            nx=len(lngs), ny=len(lats), lo1=lngs[0], la1=lats[0], lo2=lngs[-1], la2=lats[-1], dx=dx, dy=dy,
            refTime=clock.iso(at)), data=data)
    return [rec(2, "eastward_wind", u), rec(3, "northward_wind", v)]
