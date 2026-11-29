"""Interim forecast and episodes (P1), until the VayuNetra model (A12-A15) is trained.

Forecast  CAMS (Open-Meteo, 0.4 deg) served directly for PM2.5 / PM10 at the nearest CAMS cell: p50 = CAMS,
          cams = CAMS, persistence = the latest value at the target. The p10-p90 band is an ASSUMED
          +/-(20 % + 1 %/h) envelope, not calibrated; provenance says so. NAQI forecast = CPCB sub-index of the
          running 24 h mean (past CAMS hours + forecast quantile) for PM2.5 and PM10, max of the two.
          In replay the episode's archived CAMS values after the virtual clock play the forecast (labelled replay).
Episodes  P(NAQI > 200 within 24 h) per ward assuming a normal error with sd = (p90 - p10) / 2.563; start, peak,
          duration from p50; graded stage from the peak (GRAP: I 201-300, II 301-400, III 401-450, IV > 450).
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta

from .. import geodata
from .. import provenance as pv
from .. import schemas as s
from ..core import clock
from ..geo import haversine_km
from ..store import Store, hour_floor
from . import naqi

MODEL_VERSION = "cams-passthrough@p1"
HORIZONS = list(range(1, 25)) + [36, 48, 72]
THRESHOLD = 200
Z90 = 1.2816


def _rel(h: float) -> float:
    return min(0.6, 0.2 + 0.01 * h)


def _nearest_cams_cell(st: Store, lat: float, lng: float):
    with st.lock:
        cells = list(st.cams_cells.values())
    return min(cells, key=lambda c: haversine_km(lat, lng, c.lat, c.lng)) if cells else None


def _target_location(kind: str, id: str, st: Store) -> tuple[float, float] | None:  # noqa: A002
    if kind == "ward":
        w = geodata.ward(id)
        return (w.lat, w.lng) if w else None
    m = st.stations.get(id)
    return (m.lat, m.lng) if m else None


def _persistence(st: Store, kind: str, id: str, pol: str, cell, now: datetime) -> float | None:  # noqa: A002
    if kind == "station" and id in st.stations:
        r = st.latest(id, pol, now)
        if r:
            return r.value
    hit = st.cams.get((cell.id, pol))
    got = hit.at_or_before(now, timedelta(hours=3)) if hit else None
    return got[1].value if got else None


def pm_points(st: Store, cell, pol: str, now: datetime) -> list[tuple[datetime, float, float, float, float]]:
    """(valid_at, horizon_h, p10, p50, p90) from CAMS values after `now`."""
    ts = st.cams.get((cell.id, pol))
    if ts is None:
        return []
    out = []
    base = hour_floor(now)
    for h in HORIZONS:
        t = base + timedelta(hours=h)
        hit = ts.at_or_before(t, timedelta(0))
        if not hit:
            continue
        v, r = hit[1].value, _rel(h)
        out.append((t, h, max(0.0, v * (1 - r)), v, v * (1 + 1.3 * r)))
    return out


def _naqi_points(st: Store, cell, now: datetime):
    """NAQI quantiles per horizon from running 24 h means of PM2.5 and PM10 (past CAMS + forecast quantile)."""
    base = hour_floor(now)
    series = {}
    for pol in ("pm25", "pm10"):
        ts = st.cams.get((cell.id, pol))
        if ts is None:
            return []
        series[pol] = {t: g.value for t, g in ts.window(base - timedelta(hours=24), base + timedelta(hours=max(HORIZONS)))}
    out = []
    for h in HORIZONS:
        t = base + timedelta(hours=h)
        q = []
        for scale in (lambda r: 1 - r, lambda r: 1.0, lambda r: 1 + 1.3 * r):
            subs = []
            for pol, vals in series.items():
                window = [vals[t - timedelta(hours=k)] * (scale(_rel((t - timedelta(hours=k) - base).total_seconds() / 3600))
                                                           if t - timedelta(hours=k) > base else 1.0)
                          for k in range(24) if (t - timedelta(hours=k)) in vals]
                if len(window) >= naqi.MIN_HOURS_24H:
                    subs.append(naqi.sub_index(pol, sum(window) / len(window)))
            if not subs:
                break
            q.append(max(subs))
        if len(q) == 3:
            out.append((t, h, round(q[0]), round(q[1]), round(q[2])))
    return out


def forecast(st: Store, kind: str, id: str, pollutant: str, now: datetime | None = None) -> s.Forecast | None:  # noqa: A002
    now = now or clock.now()
    loc = _target_location(kind, id, st)
    if loc is None:
        return None
    cell = _nearest_cams_cell(st, *loc)
    if cell is None:
        return None
    if pollutant == "naqi":
        pts = [s.ForecastPoint(valid_at=clock.iso(t), horizon_h=h, p10=a, p50=b, p90=c) for t, h, a, b, c in _naqi_points(st, cell, now)]
    elif pollutant in ("pm25", "pm10"):
        pers = _persistence(st, kind, id, pollutant, cell, now)
        pts = [s.ForecastPoint(valid_at=clock.iso(t), horizon_h=h, p10=round(a, 1), p50=round(b, 1), p90=round(c, 1),
                               cams=round(b, 1), persistence=round(pers, 1) if pers is not None else None)
               for t, h, a, b, c in pm_points(st, cell, pollutant, now)]
    else:
        return None
    if not pts:
        return None
    note = ("CAMS forecast served directly until the VayuNetra model (A12) is trained; p10-p90 is an assumed "
            "+/-(20 % + 1 %/h) envelope, not calibrated")
    if pollutant == "naqi":
        note += "; NAQI forecast uses the PM2.5 and PM10 sub-indices only (24 h running means)"
    origin, provider = ("replay", f"replay:{st.replay_episode}") if st.is_replay else ("forecast", "open-meteo-cams")
    lineage = [MODEL_VERSION, f"cell:{cell.id}"] + (["replay: archived CAMS after the virtual clock"] if st.is_replay else [])
    p = pv.make(origin, provider, "grid-0.4deg", averaging_period="24h" if pollutant == "naqi" else "1h",
                uncertainty={"kind": "interval", "note": note}, lineage=lineage, generated_at=now)
    return s.Forecast(target=s.ForecastTarget(kind=kind, id=id), pollutant=pollutant, issued_at=clock.iso(hour_floor(now)),
                      model_version=MODEL_VERSION, points=pts, provenance=p)


def _p_exceed(p10: float, p50: float, p90: float, thr: float) -> float:
    sd = max((p90 - p10) / (2 * Z90), 1e-6)
    return 0.5 * math.erfc((thr - p50) / (sd * math.sqrt(2)))


def _stage(peak: float) -> str | None:
    if peak > 450:
        return "IV"
    if peak > 400:
        return "III"
    if peak > 300:
        return "II"
    if peak > 200:
        return "I"
    return None


def episode(st: Store, ward_id: str, now: datetime | None = None, fc: s.Forecast | None = None) -> s.Episode | None:
    now = now or clock.now()
    fc = fc or forecast(st, "ward", ward_id, "naqi", now)
    if fc is None:
        return None
    day = [p for p in fc.points if p.horizon_h <= 24]
    if not day:
        return None
    prob = max(_p_exceed(p.p10, p.p50, p.p90, THRESHOLD) for p in day)
    over = [p for p in day if p.p50 > THRESHOLD]
    peak = max(day, key=lambda p: p.p50)
    origin = "replay" if st.is_replay else "forecast"
    prov = fc.provenance.model_copy(update={"origin": origin, "uncertainty": s.Uncertainty(
        kind="interval", low=peak.p10, high=peak.p90,
        note="peak NAQI p10-p90; probability assumes a normal error within that band; interim CAMS-based forecast")})
    return s.Episode(ward_id=ward_id, threshold=THRESHOLD, probability=round(prob, 3),
                     start_at=over[0].valid_at if over else None, peak_at=peak.valid_at if over else None,
                     peak_value=peak.p50 if over else None, duration_h=float(len(over)) if over else None,
                     graded_stage=_stage(peak.p50) if over else None, provenance=prov)


def episodes(st: Store, now: datetime | None = None, min_probability: float = 0.05) -> list[s.Episode]:
    """Episode risk for every ward (wards sharing a CAMS cell share its forecast), probability >= min_probability."""
    now = now or clock.now()
    by_cell: dict[str, s.Forecast | None] = {}
    out = []
    for wid, w in geodata.wards().items():
        cell = _nearest_cams_cell(st, w.lat, w.lng)
        if cell is None:
            return []
        if cell.id not in by_cell:
            by_cell[cell.id] = forecast(st, "ward", wid, "naqi", now)
        fc = by_cell[cell.id]
        if fc is None:
            continue
        ep = episode(st, wid, now, fc.model_copy(update={"target": s.ForecastTarget(kind="ward", id=wid)}))
        if ep and ep.probability >= min_probability:
            out.append(ep)
    return sorted(out, key=lambda e: (-e.probability, e.ward_id))
