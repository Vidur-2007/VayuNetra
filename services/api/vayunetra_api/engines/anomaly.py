"""A7: anomaly engine -> pollution_event (master §1, §2.5: an anomaly opens an incident without anyone clicking).

Per station and hour (reference, low-cost and simulated; never CAMS grid cells):
  1. robust z = (x - median_72h) / max(1.4826 * MAD_72h, 10 % of median, unit floor); candidate if z >= 3 and the
     value is at least 1.5x the median and above a level that matters (PM2.5 >= 60, PM10 >= 100 ug/m3, ...).
  2. Isolation Forest on the station's multi-pollutant hourly vectors over the same 72 h (candidates only, so a
     replay step stays fast); its verdict and score are recorded and raise severity when they agree.
  3. Sensor faults are separated, never events: stations whose health is not ok (flatline / drift / offline /
     stale), a jump straight out of a 6 h flat run (stuck sensor), and physically impossible readings (PM2.5 > 1.1 x PM10).
  4. Confirmation: one reference station, or >= 2 sources within 5 km in the same hour agreeing on the same pollutant. A gas-only jump
     (NO2/SO2/CO) with no PM co-rise at that station is weak evidence and needs a second source.
  5. One event per episode: while an event within 40 km was last seen < 12 h ago, new candidates extend it
     (stations, peak) instead of opening another, so a city-wide spike yields exactly one event.
Events are stored, written through to `pollution_events` (live only) and emitted on the bus as `pollution_event`.
"""
from __future__ import annotations

import logging
import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import numpy as np
from sklearn.ensemble import IsolationForest

from .. import persist
from .. import schemas as s
from ..core import clock, events
from ..geo import haversine_km
from ..store import Store, hour_floor

log = logging.getLogger("vayunetra.anomaly")

POLLUTANTS = ("pm25", "pm10", "no2", "so2", "co")
Z_MIN = 3.0
RATIO_MIN = 1.5
MIN_LEVEL = {"pm25": 60.0, "pm10": 100.0, "no2": 80.0, "so2": 80.0, "co": 2.0}
SD_FLOOR = {"pm25": 3.0, "pm10": 5.0, "no2": 3.0, "so2": 2.0, "co": 0.1}
BASELINE_H, MIN_BASELINE = 72, 24
AGREE_KM, MERGE_KM, MERGE_H = 5.0, 40.0, 12   # merge at city scale: Hyderabad stations span ~50 km
HEALTHY = {"ok"}


@dataclass
class Candidate:
    station_id: str
    kind: str
    lat: float
    lng: float
    ward_id: str
    pollutant: str
    value: float
    baseline: float
    z: float
    if_anomaly: bool | None = None
    if_score: float | None = None
    strong: bool = True        # False: a gas-only jump with no PM co-rise at the same station


@dataclass
class Detection:
    hour: datetime
    candidates: list[Candidate] = field(default_factory=list)
    faults: list[tuple[str, str]] = field(default_factory=list)   # (station_id, reason)
    events: list[s.PollutionEvent] = field(default_factory=list)


def robust_z(x: float, history: list[float], pollutant: str) -> tuple[float, float, float]:
    """(z, median, robust sd)."""
    med = statistics.median(history)
    mad = statistics.median(abs(v - med) for v in history)
    sd = max(1.4826 * mad, 0.1 * med, SD_FLOOR[pollutant])
    return (x - med) / sd, med, sd


def _vectors(st: Store, station_id: str, pols: list[str], since: datetime, until: datetime) -> dict[datetime, list[float]]:
    cols = {}
    for p in pols:
        ts = st.readings.get((station_id, p))
        cols[p] = {t: r.value for t, r in ts.window(since, until)} if ts else {}
    hours = set.intersection(*(set(c) for c in cols.values())) if cols else set()
    return {h: [cols[p][h] for p in pols] for h in sorted(hours)}


def isolation_check(st: Store, station_id: str, hour: datetime) -> tuple[bool | None, float | None]:
    pols = [p for p in ("pm25", "pm10", "no2", "co") if (station_id, p) in st.readings]
    if not pols:
        return None, None
    vec = _vectors(st, station_id, pols, hour - timedelta(hours=BASELINE_H + 1), hour)
    if hour not in vec or len(vec) < MIN_BASELINE + 1:
        return None, None
    train = np.array([v for h, v in vec.items() if h < hour])
    x = np.array([vec[hour]])
    model = IsolationForest(n_estimators=60, max_samples=min(64, len(train)), contamination="auto", random_state=0)
    model.fit(train)
    return bool(model.predict(x)[0] == -1), round(float(-model.score_samples(x)[0]), 3)


def candidates_at(st: Store, hour: datetime) -> tuple[list[Candidate], list[tuple[str, str]]]:
    hour = hour_floor(hour)
    out, faults = [], []
    with st.lock:
        metas = [m for m in st.stations.values() if m.kind != "grid"]
    for m in metas:
        found = []
        for pol in POLLUTANTS:
            ts = st.readings.get((m.id, pol))
            if ts is None:
                continue
            hit = ts.at_or_before(hour, timedelta(0))
            if hit is None:
                continue
            x = hit[1].value
            hist = [r.value for _, r in ts.window(hour - timedelta(hours=BASELINE_H + 1), hour - timedelta(hours=1))]
            if len(hist) < MIN_BASELINE:
                continue
            z, med, _ = robust_z(x, hist, pol)
            if z >= Z_MIN and x >= RATIO_MIN * med and x >= MIN_LEVEL[pol]:
                found.append(Candidate(m.id, m.kind, m.lat, m.lng, m.ward_id, pol, x, round(med, 2), round(z, 2)))
        if not found:
            continue
        if m.health not in HEALTHY:
            faults.append((m.id, f"sensor health {m.health}"))
            continue
        stuck = next((c for c in found if _stuck_before(st, m.id, c.pollutant, hour)), None)
        if stuck is not None:
            faults.append((m.id, f"{stuck.pollutant} jumped out of a 6 h flat run (stuck sensor)"))
            continue
        pm25, pm10 = st.latest(m.id, "pm25", hour, 0), st.latest(m.id, "pm10", hour, 0)
        if pm25 and pm10 and pm25.value > 1.1 * pm10.value:
            faults.append((m.id, "PM2.5 exceeds PM10 (physically impossible)"))
            continue
        best = max(found, key=lambda c: c.z)
        if not any(c.pollutant in ("pm25", "pm10") for c in found):
            best.strong = _pm_corise(st, m.id, hour)
        best.if_anomaly, best.if_score = isolation_check(st, m.id, hour)
        out.append(best)
    return out, faults


def _stuck_before(st: Store, station_id: str, pollutant: str, hour: datetime) -> bool:
    """A run of >= 6 identical hourly values within the 9 h before this hour: a stuck sensor stepping, not air
    (checked over 9 h so the 2nd and 3rd hour after the step are caught too)."""
    ts = st.readings.get((station_id, pollutant))
    prev = [r.value for _, r in ts.window(hour - timedelta(hours=10), hour - timedelta(hours=1))] if ts else []
    return any(max(prev[i:i + 6]) - min(prev[i:i + 6]) < 0.05 for i in range(len(prev) - 5))


def _pm_corise(st: Store, station_id: str, hour: datetime) -> bool:
    """Combustion that raises a gas raises particles too: PM2.5 or PM10 z >= 1.5 at the same station and hour."""
    for pol in ("pm25", "pm10"):
        ts = st.readings.get((station_id, pol))
        hit = ts.at_or_before(hour, timedelta(0)) if ts else None
        if not hit:
            continue
        hist = [r.value for _, r in ts.window(hour - timedelta(hours=BASELINE_H + 1), hour - timedelta(hours=1))]
        if len(hist) >= MIN_BASELINE and robust_z(hit[1].value, hist, pol)[0] >= 1.5:
            return True
    return False


def _clusters(cands: list[Candidate]) -> list[list[Candidate]]:
    groups: list[list[Candidate]] = []
    for c in sorted(cands, key=lambda c: -c.z):
        for g in groups:
            if any(haversine_km(c.lat, c.lng, o.lat, o.lng) <= AGREE_KM for o in g):
                g.append(c)
                break
        else:
            groups.append([c])
    return groups


def _confirmed(group: list[Candidate]) -> bool:
    """One reference station with a consistent (strong) signal, or >= 2 sources agreeing on the same pollutant."""
    if any(c.kind == "reference" and c.strong for c in group):
        return True
    pols = [c.pollutant for c in group]
    return any(pols.count(p) >= 2 for p in set(pols))


# hourly levels in the CPCB Very Poor / Severe bands (PM2.5 121 / 251, PM10 351 / 431 ug/m3)
SEVERE_LEVEL = {"pm25": 121.0, "pm10": 351.0, "no2": 281.0, "so2": 801.0, "co": 17.1}
CRITICAL_LEVEL = {"pm25": 251.0, "pm10": 431.0, "no2": 401.0, "so2": 1601.0, "co": 34.1}


def _severity(c: Candidate, group: list[Candidate]) -> str:
    """Concentration decides; a very strong, Isolation-Forest-confirmed jump can raise warning to severe."""
    if c.value >= CRITICAL_LEVEL[c.pollutant]:
        return "critical"
    if c.value >= SEVERE_LEVEL[c.pollutant] or (c.z >= 6 and any(x.if_anomaly for x in group)):
        return "severe"
    return "warning"


_RANK = {"warning": 0, "severe": 1, "critical": 2}


def detect(st: Store, hour: datetime, emit: bool = True) -> Detection:
    hour = hour_floor(hour)
    det = Detection(hour)
    det.candidates, det.faults = candidates_at(st, hour)
    open_ = st.derived.setdefault("open_events", {})    # event id -> last seen hour
    for group in _clusters(det.candidates):
        if not _confirmed(group):
            continue
        lead = group[0]
        sev = _severity(lead, group)
        ongoing = next((e for e in reversed(st.events)
                        if hour - open_.get(e.id, clock.parse(e.detected_at)) < timedelta(hours=MERGE_H)
                        and haversine_km(lead.lat, lead.lng, e.lat, e.lng) <= MERGE_KM), None)
        if ongoing is not None:
            ids = list(dict.fromkeys(ongoing.station_ids + [c.station_id for c in group]))
            upd = {"station_ids": ids}
            if _RANK[sev] > _RANK[ongoing.severity]:
                upd["severity"] = sev
            st.add_event(ongoing.model_copy(update=upd))
            open_[ongoing.id] = hour
            continue
        ev = s.PollutionEvent(
            id=f"evt-{'replay-' if st.is_replay else ''}{lead.ward_id}-{hour:%Y%m%d%H}", ward_id=lead.ward_id,
            lat=lead.lat, lng=lead.lng, pollutant=lead.pollutant, value=lead.value, baseline=lead.baseline, z=lead.z,
            detected_at=clock.iso(hour), station_ids=[c.station_id for c in group], severity=sev, is_replay=st.is_replay)
        st.add_event(ev)
        open_[ev.id] = hour
        method = {"robust_z": lead.z, "baseline_h": BASELINE_H, "isolation_forest": lead.if_anomaly,
                  "if_score": lead.if_score, "agreeing_sources": len(group),
                  "kinds": sorted({c.kind for c in group})}
        st.derived.setdefault("event_method", {})[ev.id] = method
        det.events.append(ev)
        if not st.is_replay:
            persist.submit("pollution_events", [persist.event_row(ev, method)])
        if emit:
            events.emit("pollution_event", ev)
        log.info("pollution_event %s: %s %s=%.0f (baseline %.0f, z %.1f, %d sources)", ev.id, ev.ward_id, ev.pollutant,
                 ev.value, ev.baseline, ev.z, len(group))
    return det
