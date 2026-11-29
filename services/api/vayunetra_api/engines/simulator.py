"""A5: simulated low-cost PM sensors (always kind='simulated', origin='simulated', is_simulated=True).

12 sensors placed by farthest-point sampling over ward centroids. Each hour a sensor reads the local "truth"
(IDW of reference stations within 10 km at that hour, else the nearest CAMS grid station) times its own gain,
plus noise. Noise is seeded by (sensor, hour), so values are identical across restarts. Built-in faults for the
health checks and the anomaly engine: sim-07 drifts upward (+2 %/h of operation), sim-11 flatlines after 10 h.
"""
from __future__ import annotations

import hashlib
import random
from datetime import datetime, timedelta
from functools import lru_cache

from .. import geodata
from .. import provenance as pv
from .. import schemas as s
from ..geo import haversine_km
from ..store import StationMeta, Store, hour_floor

N_SENSORS = 12
DRIFT_SENSOR = "sim-07"
DRIFT_PER_H = 0.02
FLATLINE_SENSOR = "sim-11"
FLATLINE_AFTER_H = 10
POLLUTANTS = ("pm25", "pm10")
TRUTH_RADIUS_KM = 10.0
PROVIDER = "sensor-sim"


@lru_cache(maxsize=1)
def placements() -> tuple[tuple[str, str, float, float, float], ...]:
    """(sensor_id, ward_id, lat, lng, gain) — farthest-point sampling from Khairatabad (W091)."""
    wards = geodata.wards()
    chosen = ["W091" if "W091" in wards else sorted(wards)[0]]
    while len(chosen) < N_SENSORS:
        best = max((w for w in wards if w not in chosen),
                   key=lambda w: min(haversine_km(wards[w].lat, wards[w].lng, wards[c].lat, wards[c].lng) for c in chosen))
        chosen.append(best)
    out = []
    for i, wid in enumerate(chosen, start=1):
        sid = f"sim-{i:02d}"
        r = _rng(sid, 0)
        w = wards[wid]
        out.append((sid, wid, round(w.lat + r.uniform(-0.004, 0.004), 5), round(w.lng + r.uniform(-0.004, 0.004), 5),
                    round(r.uniform(0.85, 1.25), 3)))  # low-cost optical sensors typically over-read
    return tuple(out)


def _rng(sensor_id: str, hour_key: int) -> random.Random:
    seed = int(hashlib.sha256(f"{sensor_id}:{hour_key}".encode()).hexdigest()[:12], 16)
    return random.Random(seed)


def register(st: Store) -> None:
    for sid, wid, lat, lng, _ in placements():
        if sid not in st.stations:
            st.upsert_station(StationMeta(id=sid, name=f"Low-cost sensor {sid[-2:]} (simulated)", lat=lat, lng=lng,
                                          ward_id=wid, kind="simulated", provider=PROVIDER, is_simulated=True))


def truth(st: Store, lat: float, lng: float, pollutant: str, at: datetime) -> tuple[float, str, bool] | None:
    """(value, source lineage tag, stale) at a place and hour from reference stations, else the nearest CAMS cell."""
    refs, grid = [], None
    with st.lock:
        metas = list(st.stations.values())
    for m in metas:
        if m.kind not in ("reference", "grid"):
            continue
        ts = st.readings.get((m.id, pollutant))
        hit = ts.at_or_before(at, timedelta(hours=1)) if ts else None
        if not hit:
            continue
        d = haversine_km(lat, lng, m.lat, m.lng)
        stale = bool(hit[1].provenance.stale)
        if m.kind == "reference" and d <= TRUTH_RADIUS_KM:
            refs.append((max(d, 0.25), hit[1].value, stale))
        elif m.kind == "grid" and (grid is None or d < grid[0]):
            grid = (d, hit[1].value, m.id, stale)
    if refs:
        w = [1 / d ** 2 for d, _, _ in refs]
        return (sum(wi * v for wi, (_, v, _) in zip(w, refs)) / sum(w), "truth:reference-idw",
                any(x[2] for x in refs))
    if grid:
        return grid[1], f"truth:{grid[2]}", grid[3]
    return None


def step(st: Store, at: datetime) -> int:
    """Generate one hour of readings for every simulated sensor. Returns readings added."""
    at = hour_floor(at)
    register(st)
    epoch = st.derived.setdefault("sim_epoch", at)
    age_h = max(0, int((at - epoch).total_seconds() // 3600))
    hour_key = int(at.timestamp() // 3600)
    n = 0
    for sid, _wid, lat, lng, gain in placements():
        r = _rng(sid, hour_key)
        for pol in POLLUTANTS:
            stale = False
            if sid == FLATLINE_SENSOR and age_h >= FLATLINE_AFTER_H:
                stuck = st.series(sid, pol, 1, epoch + timedelta(hours=FLATLINE_AFTER_H - 1))
                if stuck:
                    v, lineage = stuck[-1].value, ["fault:flatline (simulated)"]
                else:
                    continue
            else:
                t = truth(st, lat, lng, pol, at)
                if t is None:
                    continue
                g = gain * (1 + DRIFT_PER_H * age_h if sid == DRIFT_SENSOR else 1)
                v = max(0.0, t[0] * g * (1 + r.gauss(0, 0.08)) + r.gauss(0, 1.5))
                stale = t[2]
                lineage = [t[1], f"gain:{g:.2f}"] + (["fault:drift (simulated)"] if sid == DRIFT_SENSOR else [])
            # in a replay every row is origin='replay'; is_simulated and the lineage keep the simulated label
            origin, provider = ("replay", f"replay:{st.replay_episode}") if st.is_replay else ("simulated", PROVIDER)
            if st.is_replay:
                lineage = [f"simulated:{PROVIDER}"] + lineage
            st.add_reading(s.Reading(station_id=sid, pollutant=pol, value=round(v, 1), unit="ug/m3",
                                     provenance=pv.make(origin, provider, "station", observed_at=at,
                                                        averaging_period="1h", quality_score=0.6, lineage=lineage,
                                                        is_simulated=True, stale=stale)))
            n += 1
    return n


def run(st: Store, since: datetime | None, upto: datetime) -> int:
    """Simulate every hour in (since, upto]; with no history, backfill 72 h."""
    upto = hour_floor(upto)
    t = hour_floor(since) + timedelta(hours=1) if since else upto - timedelta(hours=71)
    n = 0
    while t <= upto:
        n += step(st, t)
        t += timedelta(hours=1)
    return n

