"""Port functions Part B needs from Part A (master §9.2), implemented on the live/replay store.

B's `ports.py` imports this module in PORTS_MODE=inproc (after integration). Before that, PORTS_MODE=http calls
POST /api/ports/{name} with the same keyword arguments (routers/ports.py), which runs exactly these functions.
Signatures are the contract: names, parameter names and return types must not change.
All functions read "now" from the virtual clock, so during a replay they see the episode's hour.
Unknown ids raise LookupError; a function not built yet raises NotImplementedError.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from .. import geodata, store
from .. import schemas as s
from ..core import clock
from ..geo import haversine_km
from . import airquality, forecast_interim, hotspots as _hotspots
from . import forecast as _forecast

GeoJSON = dict[str, Any]


def _st() -> store.Store:
    return store.current()


def naqi_now(ward_id: str) -> s.Naqi:
    """Current ward NAQI (CPCB; IDW of reference stations, else CAMS)."""
    if geodata.ward(ward_id) is None:
        raise LookupError(f"unknown ward {ward_id!r}")
    n = airquality.current(_st(), clock.now())["ward"].get(ward_id)
    if n is None:
        raise LookupError(f"no NAQI for ward {ward_id!r} yet")
    return n


def readings_near(lat: float, lng: float, radius_km: float, hours: int) -> list[s.Reading]:
    """Hourly readings from every station within radius_km over the last `hours`, oldest first.
    Includes CAMS grid stations (provenance origin 'modelled') and simulated sensors (is_simulated=true)."""
    st = _st()
    with st.lock:
        ids = [m.id for m in st.stations.values() if haversine_km(lat, lng, m.lat, m.lng) <= radius_km]
    out = [r for sid in ids for pol in st.pollutants_of(sid) for r in st.series(sid, pol, hours)]
    return sorted(out, key=lambda r: (r.provenance.observed_at, r.station_id, r.pollutant))


def series(station_id: str, pollutant: str, hours: int) -> list[s.Reading]:
    """Hourly readings for one station and pollutant, oldest first."""
    st = _st()
    if station_id not in st.stations:
        raise LookupError(f"unknown station {station_id!r}")
    return st.series(station_id, pollutant, hours)


def weather_at(lat: float, lng: float, at: datetime) -> s.Weather:
    """Weather at the nearest grid cell, nearest hour within 3 h of `at` (past or forecast)."""
    st = _st()
    with st.lock:
        cells = list(st.weather_cells.values())
    if not cells:
        raise LookupError("no weather data yet")
    cell = min(cells, key=lambda c: haversine_km(lat, lng, c.lat, c.lng))
    at = at if at.tzinfo else at.replace(tzinfo=clock.now().tzinfo)
    hit = st.weather[cell.id].nearest(at)
    if hit is None or abs((hit[0] - at).total_seconds()) > 3 * 3600:
        raise LookupError(f"no weather within 3 h of {clock.iso(at)}")
    return hit[1]


def wind_history(lat: float, lng: float, hours: int) -> list[s.Weather]:
    """Hourly weather at the nearest grid cell for the last `hours`, oldest first (B's back-trajectory)."""
    st = _st()
    with st.lock:
        cells = list(st.weather_cells.values())
    if not cells:
        return []
    cell = min(cells, key=lambda c: haversine_km(lat, lng, c.lat, c.lng))
    now = clock.now()
    return [w for _, w in st.weather[cell.id].window(now - timedelta(hours=hours), now)]


def fires_near(lat: float, lng: float, radius_km: float, hours: int) -> list[s.Fire]:
    """FIRMS fires within radius_km detected in the last `hours`, oldest first."""
    st = _st()
    now = clock.now()
    since = now - timedelta(hours=hours)
    with st.lock:
        fires = list(st.fires.values())
    return sorted((f for f in fires if since < clock.parse(f.detected_at) <= now
                   and haversine_km(lat, lng, f.lat, f.lng) <= radius_km), key=lambda f: f.detected_at)


def features_near(lat: float, lng: float, radius_km: float, kinds: list[str]) -> GeoJSON:
    """OSM features of the given kinds within radius_km, as a GeoJSON FeatureCollection (industry/construction unnamed)."""
    bad = [k for k in kinds if k not in s.FEATURE_KINDS]
    if bad:
        raise LookupError(f"unknown feature kinds {bad}")
    return geodata.features_near(lat, lng, radius_km, list(kinds)).model_dump(mode="json", exclude_none=True)


def forecast(kind: str, id: str, pollutant: str) -> s.Forecast:  # noqa: A002  (name fixed by the contract)
    """p10/p50/p90 forecast for a station or ward: trained quantile model, CAMS fallback (labelled) without history."""
    fc = _forecast.forecast(_st(), kind, id, pollutant)
    if fc is None:
        raise LookupError(f"no {pollutant} forecast for {kind} {id!r}")
    return fc


def episode(ward_id: str) -> s.Episode | None:
    """Episode risk for a ward (P(NAQI > 200 in 24 h), start, peak, duration, GRAP stage), or None without a forecast."""
    if geodata.ward(ward_id) is None:
        raise LookupError(f"unknown ward {ward_id!r}")
    st = _st()
    fc = _forecast.forecast(st, "ward", ward_id, "naqi")
    return forecast_interim.episode(st, ward_id, fc=fc) if fc else None


def hotspots() -> list[s.Hotspot]:
    """Current hotspots, highest exposure priority first."""
    st = _st()
    with st.lock:
        return list(st.hotspots)


def ward_series(ward_id: str, pollutant: str, hours: int) -> list[s.Reading]:
    """Ward-level hourly series: the 1 km grid estimate (A9 method) at the ward centroid for each hour, oldest first.
    station_id is 'ward:<id>'. Used by B's verification."""
    w = geodata.ward(ward_id)
    if w is None:
        raise LookupError(f"unknown ward {ward_id!r}")
    import numpy as np

    from .. import provenance as pv
    st = _st()
    now = clock.now().replace(minute=0, second=0, microsecond=0)
    out = []
    for k in range(hours - 1, -1, -1):
        t = now - timedelta(hours=k)
        inp = _hotspots.inputs(st, pollutant, t)
        v, near, share = _hotspots._estimate(inp, np.array([w.lat]), np.array([w.lng]))
        if not np.isfinite(v[0]):
            continue
        origin = "replay" if st.is_replay else ("interpolated" if near[0] <= _hotspots.RADIUS_KM else "modelled")
        out.append(s.Reading(station_id=f"ward:{ward_id}", pollutant=pollutant, value=round(float(v[0]), 2),
                             unit="mg/m3" if pollutant == "co" else "ug/m3",
                             provenance=pv.make(origin, f"replay:{st.replay_episode}" if st.is_replay else _hotspots.ENGINE,
                                                "ward", observed_at=t, averaging_period="1h",
                                                lineage=[_hotspots.ENGINE, f"ward centroid {ward_id}"],
                                                is_simulated=bool(share[0] > 0.2), stale=inp.stale)))
    return out


def weather_normalised(ward_id: str, pollutant: str, hours: int) -> list[s.ForecastPoint]:
    """Weather-normalised (deweathered) hourly ward series for the last `hours`, oldest first: random-forest
    deweathering (engines/deweather.py). horizon_h <= 0 is hours before now; `observed` is the raw ward value."""
    if geodata.ward(ward_id) is None:
        raise LookupError(f"unknown ward {ward_id!r}")
    from . import deweather
    return deweather.weather_normalised(_st(), ward_id, pollutant, hours, ward_series(ward_id, pollutant, hours))


def replay_clock() -> datetime:
    """Virtual "now": the replay clock while a replay is active, else real UTC now."""
    return clock.now()


PORT_FUNCTIONS = (naqi_now, readings_near, series, weather_at, wind_history, fires_near, features_near,
                  forecast, episode, hotspots, ward_series, weather_normalised, replay_clock)
