"""OpenAQ v3 (free key, X-API-Key): Hyderabad ground stations and hourly readings.

Reference monitors (CPCB/TSPCB CAAQMS) -> kind 'reference'; other sensors -> 'lowcost'. Values are normalised to
contract units (ug/m3, CO mg/m3) with the conversion noted in lineage. Rate limit 60 req/min: calls are paced.
Licence: CC BY 4.0 (OpenAQ); underlying data from the station owners (CPCB/TSPCB).
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta

from .. import geodata
from .. import provenance as pv
from .. import schemas as s
from ..core import clock
from ..core.config import get_settings
from ..store import StationMeta, Store
from .http import Fetched, ProviderError, fetch
from .units import to_contract

log = logging.getLogger("vayunetra.ingest.openaq")
BASE = "https://api.openaq.org/v3"
POLLUTANTS = {"pm25", "pm10", "no2", "so2", "co", "o3", "nh3"}
PACE_S = 1.1


def _headers() -> dict:
    return {"X-API-Key": get_settings().openaq_api_key}


def enabled() -> bool:
    return bool(get_settings().openaq_api_key)


def fetch_locations(bbox: tuple[float, float, float, float]) -> Fetched:
    return fetch("openaq", "locations", f"{BASE}/locations", headers=_headers(),
                 params={"bbox": ",".join(f"{x:.4f}" for x in bbox), "limit": 100})


def parse_locations(store: Store, f: Fetched) -> dict[int, tuple[str, str]]:
    """Upsert stations; returns {sensor_id: (station_id, pollutant)} for pollutant sensors."""
    sensors: dict[int, tuple[str, str]] = {}
    for loc in f.payload.get("results", []):
        c = loc.get("coordinates") or {}
        lat, lng = c.get("latitude"), c.get("longitude")
        if lat is None or lng is None:
            continue
        pol_sensors = [(x["id"], x["parameter"]["name"]) for x in loc.get("sensors", [])
                       if x.get("parameter", {}).get("name") in POLLUTANTS]
        if not pol_sensors:
            continue
        sid = f"openaq-{loc['id']}"
        ward_id = geodata.ward_for_point(lat, lng) or geodata.nearest_ward(lat, lng)[0]
        store.upsert_station(StationMeta(
            id=sid, name=loc.get("name") or sid, lat=lat, lng=lng, ward_id=ward_id,
            kind="reference" if loc.get("isMonitor") else "lowcost", provider="openaq", is_simulated=False,
            external_id=str(loc["id"])))
        for sensor_id, pol in pol_sensors:
            sensors[sensor_id] = (sid, pol)
    return sensors


def fetch_hours(sensor_id: int, since: datetime, until: datetime) -> Fetched:
    return fetch("openaq", f"hours-{sensor_id}", f"{BASE}/sensors/{sensor_id}/hours", headers=_headers(),
                 params={"datetime_from": clock.iso(since), "datetime_to": clock.iso(until), "limit": 1000})


def parse_hours(store: Store, station_id: str, pollutant: str, f: Fetched, kind: str) -> int:
    n = 0
    for row in f.payload.get("results", []):
        v = row.get("value")
        unit = (row.get("parameter") or {}).get("units")
        period = row.get("period") or {}
        t_end = ((period.get("datetimeTo") or {}).get("utc"))
        if v is None or v < 0 or not unit or not t_end:
            continue
        try:
            value, cu, note = to_contract(pollutant, float(v), unit)
        except ValueError:
            continue
        t = clock.parse(t_end) - timedelta(hours=1)  # label the hour by its start, like every other series
        cov = (row.get("coverage") or {}).get("percentComplete")
        q = (0.92 if kind == "reference" else 0.6) * (min(cov, 100) / 100 if cov is not None else 1)
        store.add_reading(s.Reading(station_id=station_id, pollutant=pollutant, value=value, unit=cu,
                                    provenance=pv.make("observed", "openaq", "station", observed_at=t,
                                                       averaging_period="1h", quality_score=q,
                                                       lineage=[x for x in ("openaq:v3/sensors/hours", note) if x],
                                                       stale=f.stale)))
        n += 1
    return n


def ingest(store: Store, backfill_h: int = 72, pace: float | None = None) -> tuple[int, bool, datetime]:
    """Stations + hourly readings since the last stored hour (or backfill_h).
    Returns (readings stored, any response served from a stale snapshot, when the station list was fetched)."""
    bbox = geodata.city_bbox()
    loc = fetch_locations((bbox[0] - 0.12, bbox[1] - 0.08, bbox[2] + 0.08, bbox[3] + 0.08))
    sensors = parse_locations(store, loc)
    stale = loc.stale
    now = clock.now()
    total = 0
    for sensor_id, (sid, pol) in sensors.items():
        last = store.latest(sid, pol, now, max_age_h=backfill_h)
        since = clock.parse(last.provenance.observed_at) if last else now - timedelta(hours=backfill_h)
        try:
            f = fetch_hours(sensor_id, since, now)
            stale = stale or f.stale
            total += parse_hours(store, sid, pol, f, store.stations[sid].kind)
        except ProviderError as e:
            log.warning("%s", e)
        time.sleep(PACE_S if pace is None else pace)
    return total, stale, loc.fetched_at
