"""Recorded-shape provider responses and a mock transport, so ingestion tests never touch the network."""
from __future__ import annotations

import json
from datetime import datetime, timedelta

import httpx

from vayunetra_api.core import clock

HOURS = 6


def hours_until(now: datetime, n: int = HOURS, ahead: int = 2) -> list[str]:
    base = now.replace(minute=0, second=0, microsecond=0)
    return [(base - timedelta(hours=n - 1 - i)).strftime("%Y-%m-%dT%H:%M") for i in range(n + ahead)]


def open_meteo_weather(n_cells: int, now: datetime) -> list[dict]:
    t = hours_until(now)
    k = len(t)
    return [{"hourly": {"time": t, "temperature_2m": [24.0 + i * 0.1 for i in range(k)],
                        "relative_humidity_2m": [55] * k, "wind_speed_10m": [2.0] * k,
                        "wind_direction_10m": [80 + c] * k, "surface_pressure": [963.0] * k,
                        "boundary_layer_height": [400] * k, "precipitation": [0.0] * k}} for c in range(n_cells)]


def open_meteo_aq(n_cells: int, now: datetime) -> list[dict]:
    t = hours_until(now)
    k = len(t)
    return [{"hourly": {"time": t, "pm2_5": [40.0 + c] * k, "pm10": [70.0 + c] * k, "nitrogen_dioxide": [20.0] * k,
                        "sulphur_dioxide": [8.0] * k, "carbon_monoxide": [450.0] * k, "ozone": [60.0] * k,
                        "ammonia": [None] * k, "aerosol_optical_depth": [0.3] * k, "dust": [1.0] * k}}
            for c in range(n_cells)]


OPENAQ_LOCATIONS = {"results": [
    {"id": 101, "name": "Zoo Park, Hyderabad - TSPCB", "isMonitor": True,
     "coordinates": {"latitude": 17.3497, "longitude": 78.4510},
     "sensors": [{"id": 1001, "parameter": {"name": "pm25", "units": "µg/m³"}},
                 {"id": 1002, "parameter": {"name": "pm10", "units": "µg/m³"}},
                 {"id": 1003, "parameter": {"name": "no2", "units": "ppm"}},
                 {"id": 1004, "parameter": {"name": "temperature", "units": "c"}}]},
    {"id": 202, "name": "Community sensor", "isMonitor": False,
     "coordinates": {"latitude": 17.4400, "longitude": 78.4900},
     "sensors": [{"id": 2001, "parameter": {"name": "pm25", "units": "µg/m³"}}]},
    {"id": 303, "name": "No pollutants", "isMonitor": True, "coordinates": {"latitude": 17.40, "longitude": 78.40},
     "sensors": [{"id": 3001, "parameter": {"name": "relativehumidity", "units": "%"}}]},
]}


def openaq_hours(sensor_id: int, now: datetime) -> dict:
    unit = "ppm" if sensor_id == 1003 else "µg/m³"
    base = now.replace(minute=0, second=0, microsecond=0)
    rows = []
    for i in range(HOURS):
        end = base - timedelta(hours=HOURS - 1 - i)
        v = 0.02 if unit == "ppm" else 50.0 + i
        rows.append({"value": v, "parameter": {"name": "x", "units": unit},
                     "period": {"datetimeFrom": {"utc": clock.iso(end - timedelta(hours=1))}, "datetimeTo": {"utc": clock.iso(end)}},
                     "coverage": {"percentComplete": 100 if i else 50}})
    rows.append({"value": -999, "parameter": {"units": unit}, "period": {"datetimeTo": {"utc": clock.iso(base)}}})
    return {"results": rows}


def firms_csv(now: datetime) -> str:
    d = now - timedelta(hours=3)
    head = "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,confidence,version,bright_ti5,frp,daynight"
    return "\n".join([head,
                      f"17.86,78.95,330.1,0.4,0.4,{d:%Y-%m-%d},{d:%H%M},N,VIIRS,n,2.0NRT,290.2,14.2,D",
                      f"18.21,79.11,340.5,0.4,0.4,{d:%Y-%m-%d},{int(d.strftime('%H%M')):d},N,VIIRS,h,2.0NRT,295.0,31.8,D",
                      "bad,row"]) + "\n"


class Recorder:
    """httpx transport: routes by host/path, records requests, can be told to fail a host."""

    def __init__(self, now: datetime | None = None):
        self.now = now or clock.now()
        self.requests: list[httpx.Request] = []
        self.fail_hosts: set[str] = set()

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        host, path = request.url.host, request.url.path
        if host in self.fail_hosts:
            raise httpx.ConnectError("simulated outage", request=request)
        n_cells = len(str(request.url.params.get("latitude", "")).split(","))
        if host == "api.open-meteo.com":
            return httpx.Response(200, json=open_meteo_weather(n_cells, self.now))
        if host == "air-quality-api.open-meteo.com":
            return httpx.Response(200, json=open_meteo_aq(n_cells, self.now))
        if host == "api.openaq.org":
            if path.endswith("/locations"):
                return httpx.Response(200, json=OPENAQ_LOCATIONS)
            sid = int(path.split("/")[3])
            return httpx.Response(200, json=openaq_hours(sid, self.now))
        if host == "firms.modaps.eosdis.nasa.gov":
            return httpx.Response(200, text=firms_csv(self.now) if "VIIRS_SNPP" in path else "")
        return httpx.Response(404, text=json.dumps({"error": "unmocked"}))

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)
