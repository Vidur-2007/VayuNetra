"""A4: station and ward NAQI from the store (engine: engines/naqi.py, CPCB rules).

Station NAQI   from the station's own hourly series (24 h means / max 8 h means, CPCB completeness).
Ward NAQI      per pollutant: inverse-distance (power 2) mix of healthy *reference* stations within 10 km of the ward
               centroid; where none has that pollutant, the nearest CAMS grid station (modelled). Simulated and
               low-cost sensors never enter NAQI (they are not reference grade) but feed hotspots.
Results are cached per hour in store.derived and recomputed after each pipeline run.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .. import geodata
from .. import provenance as pv
from .. import schemas as s
from ..core import clock
from ..geo import haversine_km
from ..store import Store, hour_floor
from . import naqi

REF_RADIUS_KM = 10.0
UNHEALTHY = {"flatline", "drift", "offline"}
ENGINE = "vayunetra-naqi@v1"


@dataclass
class StationAverages:
    station_id: str
    conc: dict[str, float] = field(default_factory=dict)       # CPCB-averaged concentration per pollutant
    hours: dict[str, int] = field(default_factory=dict)        # valid hours used
    quality: float = 1.0
    origin: str = "observed"
    provider: str = ""
    is_simulated: bool = False
    stale: bool = False
    lineage: list[str] = field(default_factory=list)


def station_averages(st: Store, station_id: str, at: datetime) -> StationAverages:
    meta = st.stations[station_id]
    out = StationAverages(station_id, provider=meta.provider, is_simulated=meta.is_simulated)
    qs, origins = [], set()
    for pol in st.pollutants_of(station_id):
        if pol not in naqi.AVERAGING:
            continue
        rows = st.series(station_id, pol, 24, at)
        hourly = {hour_floor(_t(r)): r.value for r in rows}
        conc, used = naqi.averaged(pol, hourly, at)
        if conc is None:
            continue
        out.conc[pol] = round(conc, 3 if pol == "co" else 1)
        out.hours[pol] = used
        for r in rows:
            qs.append(r.provenance.quality_score if r.provenance.quality_score is not None else 0.8)
            origins.add(r.provenance.origin)
            out.is_simulated = out.is_simulated or r.provenance.is_simulated
            out.stale = out.stale or bool(r.provenance.stale)
            if r.provenance.origin == "replay":
                out.provider = r.provenance.provider  # 'replay:<episode>'

    out.quality = sum(qs) / len(qs) if qs else 0.0
    out.origin = "replay" if "replay" in origins else ("simulated" if "simulated" in origins else
                                                        ("modelled" if "modelled" in origins else "observed"))
    return out


def _t(r: s.Reading) -> datetime:
    return clock.parse(r.provenance.observed_at)


def _completeness_level(hours: dict[str, int]) -> tuple[str, str]:
    if not hours:
        return "low", "no complete averaging window"
    frac = min(h / (24 if naqi.AVERAGING[p] == "24h" else 8) for p, h in hours.items())
    level = "high" if frac >= 0.9 else ("medium" if frac >= 0.7 else "low")
    worst = min(hours, key=lambda p: hours[p] / (24 if naqi.AVERAGING[p] == "24h" else 8))
    return level, f"completeness: {worst} {hours[worst]}/{24 if naqi.AVERAGING[worst] == '24h' else 8} h"


def station_naqi(st: Store, station_id: str, at: datetime, avg: StationAverages | None = None) -> s.Naqi | None:
    avg = avg or station_averages(st, station_id, at)
    if not avg.conc:
        return None
    res = naqi.compute(avg.conc)
    meta = st.stations[station_id]
    level, note = _completeness_level(avg.hours)
    resolution = "grid-0.4deg" if meta.kind == "grid" else "station"
    p = pv.make(avg.origin, avg.provider or meta.provider, resolution, observed_at=hour_floor(at), averaging_period="24h",
                quality_score=avg.quality, uncertainty={"kind": "quality", "level": level, "note": note},
                lineage=[f"{ENGINE}", f"station:{station_id}"], is_simulated=avg.is_simulated, stale=avg.stale)
    return s.Naqi(value=res.value, band=res.band, dominant=res.dominant, sufficient=res.sufficient,
                  sub_indices=res.sub_indices, provenance=p)


@dataclass
class WardMix:
    conc: dict[str, float]
    sources: dict[str, str]              # pollutant -> 'stations' | 'cams'
    nearest_km: float
    quality: float
    lineage: list[str]
    is_simulated: bool
    stale: bool
    replay_provider: str | None


def ward_mix(st: Store, ward: geodata.WardGeo, avgs: dict[str, StationAverages]) -> WardMix | None:
    refs, grids = [], []
    for sid, a in avgs.items():
        m = st.stations[sid]
        d = haversine_km(ward.lat, ward.lng, m.lat, m.lng)
        if m.kind == "reference" and m.health not in UNHEALTHY and d <= REF_RADIUS_KM:
            refs.append((d, a))
        elif m.kind == "grid":
            grids.append((d, a))
    grids.sort(key=lambda x: x[0])
    conc, sources, lineage, qs = {}, {}, [ENGINE], []
    nearest = min((d for d, _ in refs), default=None)
    sim = stale = False
    replay_provider = None
    for pol in naqi.AVERAGING:
        cands = [(max(d, 0.25), a) for d, a in refs if pol in a.conc]
        if cands:
            w = [1 / d ** 2 for d, _ in cands]
            conc[pol] = sum(wi * a.conc[pol] for wi, (_, a) in zip(w, cands)) / sum(w)
            sources[pol] = "stations"
            used = [a for _, a in cands]
        else:
            g = next(((d, a) for d, a in grids if pol in a.conc), None)
            if g is None:
                continue
            conc[pol] = g[1].conc[pol]
            sources[pol] = "cams"
            used = [g[1]]
        for a in used:
            tag = f"station:{a.station_id}"
            if tag not in lineage:
                lineage.append(tag)
            qs.append(a.quality)
            sim, stale = sim or a.is_simulated, stale or a.stale
            if a.origin == "replay":
                replay_provider = a.provider
    if not conc:
        return None
    return WardMix(conc, sources, nearest if nearest is not None else 99.0, sum(qs) / len(qs), lineage, sim, stale,
                   replay_provider)


def ward_naqi_from_mix(mix: WardMix, at: datetime, is_replay: bool) -> s.Naqi:
    res = naqi.compute(mix.conc)
    from_stations = any(v == "stations" for v in mix.sources.values())
    if from_stations:
        r = min(0.5, 0.1 + 0.02 * mix.nearest_km)
        note = f"IDW of reference stations within {REF_RADIUS_KM:.0f} km; nearest {mix.nearest_km:.1f} km"
    else:
        r = 0.4
        note = "no reference station within 10 km: CAMS 0.4 deg model value, not bias-corrected"
    cams_pols = sorted(p for p, v in mix.sources.items() if v == "cams")
    if from_stations and cams_pols:
        note += f"; CAMS used for {', '.join(cams_pols)}"
    lo = naqi.compute({p: v * (1 - r) for p, v in mix.conc.items()}).value
    hi = naqi.compute({p: v * (1 + r) for p, v in mix.conc.items()}).value
    origin = "replay" if is_replay else ("interpolated" if from_stations else "modelled")
    provider = mix.replay_provider if (is_replay and mix.replay_provider) else ENGINE
    p = pv.make(origin, provider, "ward", observed_at=hour_floor(at), averaging_period="24h", quality_score=mix.quality,
                uncertainty={"kind": "interval", "low": lo, "high": hi, "note": note}, lineage=mix.lineage,
                is_simulated=mix.is_simulated, stale=mix.stale)
    return s.Naqi(value=res.value, band=res.band, dominant=res.dominant, sufficient=res.sufficient,
                  sub_indices=res.sub_indices, provenance=p)


def compute_all(st: Store, at: datetime) -> dict:
    """Station averages, station NAQI and ward NAQI for the hour of `at`; cached in st.derived['naqi']."""
    at = hour_floor(at)
    with st.lock:
        sids = list(st.stations)
    avgs = {sid: station_averages(st, sid, at) for sid in sids}
    avgs = {sid: a for sid, a in avgs.items() if a.conc}
    station = {sid: station_naqi(st, sid, at, a) for sid, a in avgs.items()}
    mixes = {wid: ward_mix(st, w, avgs) for wid, w in geodata.wards().items()}
    ward = {wid: ward_naqi_from_mix(m, at, st.is_replay) for wid, m in mixes.items() if m is not None}
    out = {"at": at, "averages": avgs, "station": {k: v for k, v in station.items() if v}, "ward": ward, "mix": mixes}
    with st.lock:
        st.derived["naqi"] = out
    return out


def current(st: Store, at: datetime) -> dict:
    cached = st.derived.get("naqi")
    if cached is None or cached["at"] != hour_floor(at):
        cached = compute_all(st, at)
    return cached
