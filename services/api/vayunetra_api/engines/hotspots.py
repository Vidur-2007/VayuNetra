"""A9: 1 km interpolated grid and hotspots.

Grid       0.01 deg cells inside GHMC. Value = inverse-distance (power 2, min 0.5 km, radius 8 km) mix of healthy
           stations at that hour (reference weight 1, low-cost/simulated 0.5) plus a CAMS background term with the
           weight of a reference station 4 km away, so local signals fade within a few km and CAMS takes over. Interval = leave-one-out IDW error
           at the stations, widened with distance to the nearest station (CAMS-only cells: +/-40 %).
Hotspots   DBSCAN (haversine, eps 1.5 km, >= 3 cells) on cells above Poor (hourly PM2.5 > 90 or PM10 > 250 ug/m3).
           exposure_priority = severity x duration x population_est x sensitive-site factor (each in [0.1, 1],
           sensitive factor 1-2). population_est is the labelled equal-share ward estimate (geodata). Hotspots are
           tracked across hours (centroid within 2 km keeps the id and adds duration).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache

import numpy as np
from sklearn.cluster import DBSCAN

from .. import geo, geodata
from .. import provenance as pv
from .. import schemas as s
from ..store import Store, hour_floor

STEP = 0.01
RADIUS_KM, MIN_D_KM = 8.0, 0.5
BG_DIST_KM = 4.0                 # CAMS background weighs like a reference station 4 km away
BG_WEIGHT = 1 / BG_DIST_KM ** 2
HOT = {"pm25": 90.0, "pm10": 250.0}
EPS_KM, MIN_CELLS, TRACK_KM = 1.5, 3, 2.0
ENGINE = "vayunetra-idw@v1"
HS_ENGINE = "vayunetra-hotspots@v1"
EARTH = geo.EARTH_KM


@dataclass(frozen=True)
class Cells:
    lat: np.ndarray
    lng: np.ndarray
    ward: tuple[str, ...]


@lru_cache(maxsize=1)
def cells() -> Cells:
    x0, y0, x1, y1 = geodata.city_bbox()
    lats, lngs, wards = [], [], []
    for la in np.arange(round(y0, 2), y1 + STEP / 2, STEP):
        for lo in np.arange(round(x0, 2), x1 + STEP / 2, STEP):
            wid = geodata.ward_for_point(float(la), float(lo), snap_km=0.7)
            if wid:
                lats.append(round(float(la), 4))
                lngs.append(round(float(lo), 4))
                wards.append(wid)
    return Cells(np.array(lats), np.array(lngs), tuple(wards))


def _dist(lat1, lng1, lat2, lng2) -> np.ndarray:
    """Haversine km between every point of set 1 (rows) and set 2 (columns)."""
    p1, p2 = np.radians(lat1)[:, None], np.radians(lat2)[None, :]
    dp = p2 - p1
    dl = np.radians(lng2)[None, :] - np.radians(lng1)[:, None]
    a = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * EARTH * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


@dataclass
class Inputs:
    lat: np.ndarray
    lng: np.ndarray
    val: np.ndarray
    wt: np.ndarray
    sim: np.ndarray
    stale: bool
    bg_lat: np.ndarray
    bg_lng: np.ndarray
    bg_val: np.ndarray
    n_ref: int
    n_sim: int


def inputs(st: Store, pollutant: str, at: datetime) -> Inputs:
    at = hour_floor(at)
    lat, lng, val, wt, sim, bl, bg, bv = [], [], [], [], [], [], [], []
    stale = False
    n_ref = n_sim = 0
    with st.lock:
        metas = list(st.stations.values())
    for m in metas:
        ts = st.readings.get((m.id, pollutant))
        hit = ts.at_or_before(at, timedelta(hours=1)) if ts else None
        if not hit:
            continue
        r = hit[1]
        stale = stale or bool(r.provenance.stale)
        if m.kind == "grid":
            bl.append(m.lat), bg.append(m.lng), bv.append(r.value)
        elif m.health == "ok":
            lat.append(m.lat), lng.append(m.lng), val.append(r.value)
            wt.append(1.0 if m.kind == "reference" else 0.5)
            sim.append(m.is_simulated or r.provenance.is_simulated)
            n_ref += m.kind == "reference"
            n_sim += m.kind != "reference"
    a = np.array
    return Inputs(a(lat, float), a(lng, float), a(val, float), a(wt, float), a(sim, bool), stale,
                  a(bl, float), a(bg, float), a(bv, float), n_ref, n_sim)


def _estimate(inp: Inputs, qlat: np.ndarray, qlng: np.ndarray, skip: int | None = None):
    """(value, nearest-station km, simulated weight share) at query points."""
    n = len(qlat)
    num, den = np.zeros(n), np.zeros(n)
    nearest = np.full(n, np.inf)
    sim_w = np.zeros(n)
    if len(inp.val):
        d = _dist(qlat, qlng, inp.lat, inp.lng)
        if skip is not None:
            d[:, skip] = np.inf
        w = np.where(d <= RADIUS_KM, inp.wt / np.maximum(d, MIN_D_KM) ** 2, 0.0)
        num += w @ inp.val
        den += w.sum(axis=1)
        sim_w = (w * inp.sim).sum(axis=1)
        nearest = d.min(axis=1)
    if len(inp.bg_val):
        bd = _dist(qlat, qlng, inp.bg_lat, inp.bg_lng)
        bgv = inp.bg_val[bd.argmin(axis=1)]
        num += BG_WEIGHT * bgv
        den += BG_WEIGHT
    with np.errstate(invalid="ignore", divide="ignore"):
        v = np.where(den > 0, num / den, np.nan)
        share = np.where(den > 0, sim_w / den, 0.0)
    return v, nearest, share


def loo_rmse(inp: Inputs) -> float | None:
    if len(inp.val) < 3:
        return None
    errs = []
    for j in range(len(inp.val)):
        v, near, _ = _estimate(inp, inp.lat[j:j + 1], inp.lng[j:j + 1], skip=j)
        if np.isfinite(v[0]) and near[0] <= RADIUS_KM:
            errs.append(v[0] - inp.val[j])
    return float(np.sqrt(np.mean(np.square(errs)))) if len(errs) >= 2 else None


@dataclass
class Grid:
    at: datetime
    pollutant: str
    value: np.ndarray
    low: np.ndarray
    high: np.ndarray
    nearest_km: np.ndarray
    sim_share: np.ndarray
    stale: bool
    n_ref: int
    n_sim: int
    rmse: float | None


def grid(st: Store, pollutant: str, at: datetime) -> Grid:
    at = hour_floor(at)
    key = ("grid", pollutant, at)
    cached = st.derived.get(key)
    if cached is not None:
        return cached
    c = cells()
    inp = inputs(st, pollutant, at)
    v, near, share = _estimate(inp, c.lat, c.lng)
    rmse = loo_rmse(inp)
    station_err = (rmse if rmse is not None else 0.25 * np.nan_to_num(v)) * (0.5 + np.minimum(near, RADIUS_KM) / RADIUS_KM)
    err = np.where(near <= RADIUS_KM, station_err, 0.4 * np.nan_to_num(v))
    g = Grid(at, pollutant, v, np.maximum(0, v - err), v + err, near, share, inp.stale, inp.n_ref, inp.n_sim, rmse)
    with st.lock:
        for k in [k for k in st.derived if isinstance(k, tuple) and k[0] == "grid" and k[2] < at - timedelta(hours=3)]:
            del st.derived[k]
        st.derived[key] = g
    return g


def _prov(st: Store, at: datetime, near: float, share: float, stale: bool, low: float, high: float, provider: str,
          note: str, lineage: list[str]) -> s.Provenance:
    origin = "replay" if st.is_replay else ("interpolated" if near <= RADIUS_KM else "modelled")
    return pv.make(origin, f"replay:{st.replay_episode}" if st.is_replay else provider, "grid-1km", observed_at=at,
                   averaging_period="1h", uncertainty={"kind": "interval", "low": round(low, 1), "high": round(high, 1), "note": note},
                   lineage=lineage, is_simulated=share > 0.2, stale=stale)


def grid_geojson(st: Store, pollutant: str, at: datetime) -> s.GridCollection:
    g = grid(st, pollutant, at)
    c = cells()
    feats = []
    lineage = [ENGINE, f"inputs: {g.n_ref} reference, {g.n_sim} low-cost/simulated, CAMS background"]
    note = f"leave-one-out RMSE {g.rmse:.1f}" if g.rmse is not None else "too few stations for cross-validation"
    for i in range(len(c.lat)):
        if not np.isfinite(g.value[i]):
            continue
        p = _prov(st, g.at, g.nearest_km[i], g.sim_share[i], g.stale, g.low[i], g.high[i], ENGINE, note, lineage)
        feats.append(s.GridFeature(type="Feature", geometry=s.GridPoint(type="Point", coordinates=(float(c.lng[i]), float(c.lat[i]))),
                                   properties=s.GridProps(value=round(float(g.value[i]), 1), provenance=p)))
    return s.GridCollection(type="FeatureCollection", features=feats)


def _severity(pm25: float, pm10: float) -> str:
    """Hourly levels in the CPCB Severe / Very Poor bands for either PM fraction."""
    if pm25 >= 251 or pm10 >= 431:
        return "critical"
    if pm25 >= 121 or pm10 >= 351:
        return "severe"
    return "warning"


def detect(st: Store, at: datetime) -> list[s.Hotspot]:
    at = hour_floor(at)
    c = cells()
    g25, g10 = grid(st, "pm25", at), grid(st, "pm10", at)
    hot = np.zeros(len(c.lat), bool)
    for g in (g25, g10):
        hot |= np.nan_to_num(g.value) > HOT[g.pollutant]
    idx = np.flatnonzero(hot)
    prev = st.derived.get("hotspot_prev", [])
    out: list[s.Hotspot] = []
    if len(idx) >= MIN_CELLS:
        coords = np.radians(np.column_stack([c.lat[idx], c.lng[idx]]))
        labels = DBSCAN(eps=EPS_KM / EARTH, min_samples=MIN_CELLS, metric="haversine").fit_predict(coords)
        for k, lab in enumerate(sorted(set(labels) - {-1})):
            members = idx[labels == lab]
            out.append(_hotspot(st, at, members, g25, g10, prev, k))
    with st.lock:
        st.derived["hotspot_prev"] = [(h.id, h.centroid, h.duration_h) for h in out]
        st.hotspots = sorted(out, key=lambda h: -h.exposure_priority)
    return st.hotspots


def _hotspot(st: Store, at: datetime, members: np.ndarray, g25: Grid, g10: Grid, prev, k: int) -> s.Hotspot:
    c = cells()
    lat, lng = float(c.lat[members].mean()), float(c.lng[members].mean())
    match = next((p for p in prev if geo.haversine_km(lat, lng, p[1][1], p[1][0]) <= TRACK_KM), None)
    hid = match[0] if match else f"hs-{at:%Y%m%d%H}-{k + 1}"
    duration = (match[2] + 1) if match else 1
    pm25 = np.nan_to_num(g25.value[members])
    j = int(pm25.argmax())
    peak = float(pm25[j])
    peak10 = float(np.nan_to_num(g10.value[members]).max())
    h = STEP / 2
    corners = [(float(c.lng[i]) + dx, float(c.lat[i]) + dy) for i in members for dx in (-h, h) for dy in (-h, h)]
    ring = [[round(x, 5), round(y, 5)] for x, y in geo.convex_hull(corners)]
    ward_ids = sorted(set(c.ward[i] for i in members))
    area = len(members) * (111.32 * np.cos(np.radians(lat)) * STEP) * (110.574 * STEP)
    pop = sum(geodata.ward(w).density_est for w in ward_ids) / len(ward_ids) * area
    radius = max(geo.haversine_km(lat, lng, float(c.lat[i]), float(c.lng[i])) for i in members) + 0.5
    sites = geodata.sensitive_sites_near(lat, lng, radius)
    f_sev = min(1.0, max(0.1, peak / 250, peak10 / 430))
    f_dur = min(1.0, max(1 / 6, duration / 6))
    f_pop = min(1.0, max(0.1, pop / 100_000))
    f_sen = 1 + 0.25 * min(len(sites), 4)
    factors = [s.HotspotFactor(name="severity", value=round(f_sev, 3), weight=1.0),
               s.HotspotFactor(name="duration", value=round(f_dur, 3), weight=1.0),
               s.HotspotFactor(name="population_est", value=round(f_pop, 3), weight=1.0),
               s.HotspotFactor(name="sensitive_sites", value=round(f_sen, 3), weight=1.0)]
    mi = members[j]
    note = (f"peak PM2.5 cell interval; peak PM10 {peak10:.0f}; population_est {pop:,.0f} (equal-share ward estimate, not census); "
            f"exposure_priority = product of factors")
    p = _prov(st, at, float(g25.nearest_km[mi]), float(g25.sim_share[members].max()), g25.stale or g10.stale,
              float(g25.low[mi]), float(g25.high[mi]), HS_ENGINE, note,
              [HS_ENGINE, ENGINE, f"{len(members)} cells above Poor", f"DBSCAN eps {EPS_KM} km"])
    return s.Hotspot(id=hid, centroid=(round(lng, 5), round(lat, 5)), polygon=s.GeoPolygon(type="Polygon", coordinates=[ring]),
                     ward_ids=ward_ids, peak_pm25=round(peak, 1), duration_h=duration, severity=_severity(peak, peak10),
                     exposure_priority=round(float(np.prod([f.value for f in factors])), 4), factors=factors, sensitive_sites=sites,
                     provenance=p)
