"""A14 / A15 / A20: serve the trained quantile forecast (ml/train_forecast.py), episodes from it, SHAP drivers.

Station forecast  features built exactly as in training from the store at the issue hour (virtual clock in replay):
                  48 h of the station's own series, weather now and at the valid time, CAMS at the valid time,
                  IST time and festival flags. Quantiles at the trained horizons (1/6/12/24/48/72 h) are interpolated
                  linearly to hourly points and sorted (no crossing). Horizons where the model lost to CAMS on the
                  test set are served from CAMS (none at present); provenance names them.
CAMS fallback     when the station has < 36 of the last 48 h (or no station is near a ward): CAMS at the valid time
                  times the empirical observed/CAMS ratio quantiles from the test set (bias-corrected, labelled).
Ward forecast     the nearest healthy reference station within 10 km with enough history; else CAMS fallback.
NAQI forecast     CPCB sub-index of the 24 h running mean (observed past + forecast quantile) of PM2.5 and PM10.
Drivers           explain=true: LightGBM pred_contrib (TreeSHAP) of the p50 24 h model, top 5 by |impact| (ug/m3).
"""
from __future__ import annotations

import gzip
import json
import math
from datetime import datetime, timedelta
from functools import lru_cache

import lightgbm as lgb
import numpy as np

from .. import geodata
from .. import provenance as pv
from .. import schemas as s
from ..core import clock
from ..core.config import MODELS_DIR, REPO_DIR
from ..geo import haversine_km
from ..store import Store, hour_floor
from . import forecast_interim, naqi

MODEL_DIR = MODELS_DIR / "forecast"
LAGS = (0, 1, 2, 3, 6, 12, 24, 48)
POINT_HORIZONS = list(range(1, 25)) + [36, 48, 72]
MIN_HISTORY_H = 36
WARD_RADIUS_KM = 10.0
IST = timedelta(hours=5, minutes=30)


@lru_cache(maxsize=1)
def meta() -> dict:
    return json.loads((MODEL_DIR / "metrics.json").read_text(encoding="utf-8"))


def available() -> bool:
    return (MODEL_DIR / "metrics.json").exists()


@lru_cache(maxsize=None)
def booster(pol: str, h: int, q: int) -> lgb.Booster:
    with gzip.open(MODEL_DIR / f"{pol}_h{h}_q{q}.txt.gz", "rt", encoding="utf-8") as fh:
        return lgb.Booster(model_str=fh.read())


@lru_cache(maxsize=1)
def _training_names() -> dict[str, str]:
    """station name -> training id (site_N); OpenAQ and CPCB use the same CAAQMS names."""
    st = json.loads((REPO_DIR / "data" / "history" / "stations.json").read_text(encoding="utf-8"))["stations"]
    return {x["name"].lower(): x["id"] for x in st}


def station_code(st: Store, station_id: str) -> float:
    codes = meta()["stations"]
    sid = station_id.removeprefix("cpcb-")
    if sid in codes:
        return float(codes[sid])
    m = st.stations.get(station_id)
    site = _training_names().get(m.name.lower()) if m else None
    return float(codes[site]) if site in codes else math.nan     # unseen station: LightGBM treats it as missing


def _hourly(st: Store, sid: str, pol: str, t: datetime, hours: int) -> dict[datetime, float]:
    ts = st.readings.get((sid, pol))
    return {k: r.value for k, r in ts.window(t - timedelta(hours=hours), t)} if ts else {}


def _cell_value(st: Store, cells: dict, series: dict, lat: float, lng: float, key: str, t: datetime):
    if not cells:
        return None
    cell = min(cells.values(), key=lambda c: haversine_km(lat, lng, c.lat, c.lng))
    ts = series.get((cell.id, key) if key else cell.id)
    hit = ts.at_or_before(t, timedelta(0)) if ts else None
    return hit[1] if hit else None


def _festivals(valid: datetime) -> dict[str, int]:
    day = (valid + IST - timedelta(hours=6)).strftime("%Y-%m-%d")
    return {f"fest_{k}": int(day in v) for k, v in meta()["festivals"].items()}


def history_hours(st: Store, sid: str, pol: str, t: datetime) -> int:
    return len(_hourly(st, sid, pol, t, 48))


def features(st: Store, sid: str, pol: str, t: datetime, h: int) -> list[float] | None:
    m = st.stations[sid]
    other = "pm10" if pol == "pm25" else "pm25"
    x = _hourly(st, sid, pol, t, 49)
    if t not in x:
        return None
    lag = lambda k: x.get(t - timedelta(hours=k), math.nan)  # noqa: E731
    last = [x[t - timedelta(hours=k)] for k in range(24) if t - timedelta(hours=k) in x]
    last6 = [x[t - timedelta(hours=k)] for k in range(6) if t - timedelta(hours=k) in x]
    o = _hourly(st, sid, other, t, 24)
    o24 = list(o.values())
    f: dict[str, float] = {f"{pol}_lag{k}": lag(k) for k in LAGS}
    f[f"{pol}_mean6"] = float(np.mean(last6)) if len(last6) >= 3 else math.nan
    f[f"{pol}_mean24"] = float(np.mean(last)) if len(last) >= 12 else math.nan
    f[f"{pol}_std24"] = float(np.std(last, ddof=1)) if len(last) >= 12 else math.nan
    f[f"{other}_lag0"] = o.get(t, math.nan)
    f[f"{other}_mean24"] = float(np.mean(o24)) if len(o24) >= 12 else math.nan
    for gas in ("no2", "co", "o3"):
        f[f"{gas}_lag0"] = _hourly(st, sid, gas, t, 1).get(t, math.nan)
    w0 = _cell_value(st, st.weather_cells, st.weather, m.lat, m.lng, "", t)
    f["w_ws_t0"] = w0.wind_speed_ms if w0 else math.nan
    f["w_blh_t0"] = (w0.blh_m if w0 and w0.blh_m is not None else math.nan)
    f["station"] = station_code(st, sid)
    valid = t + timedelta(hours=h)
    w = _cell_value(st, st.weather_cells, st.weather, m.lat, m.lng, "", valid)
    for name, attr in (("w_temp", "temp_c"), ("w_rh", "rh"), ("w_ws", "wind_speed_ms"), ("w_blh", "blh_m"), ("w_precip", "precip_mm")):
        v = getattr(w, attr) if w else None
        f[name] = v if v is not None else math.nan
    if w:
        rad = math.radians(w.wind_dir_deg)
        f["w_u"], f["w_v"] = -w.wind_speed_ms * math.sin(rad), -w.wind_speed_ms * math.cos(rad)
    else:
        f["w_u"] = f["w_v"] = math.nan
    c = _cell_value(st, st.cams_cells, st.cams, m.lat, m.lng, pol, valid)
    f[f"cams_{pol}"] = c.value if c else math.nan
    ist = valid + IST
    f["hour_ist"], f["weekday"], f["month"] = ist.hour, ist.weekday(), ist.month
    f.update(_festivals(valid))
    return [float(f[name]) for name in feature_names(pol, h)]


@lru_cache(maxsize=None)
def feature_names(pol: str, h: int) -> tuple[str, ...]:
    """The booster's own feature order (authoritative; differs per pollutant)."""
    return tuple(booster(pol, h, 50).feature_name())


def _interp(points: dict[int, tuple[float, float, float]], h: float) -> tuple[float, float, float]:
    hs = sorted(points)
    if h <= hs[0]:
        return points[hs[0]]
    for a, b in zip(hs, hs[1:]):
        if a <= h <= b:
            w = (h - a) / (b - a)
            return tuple(points[a][i] * (1 - w) + points[b][i] * w for i in range(3))
    return points[hs[-1]]


def station_quantiles(st: Store, sid: str, pol: str, t: datetime) -> dict[int, tuple[float, float, float]] | None:
    """{trained horizon: (p10, p50, p90)} for one station, cached per issue hour."""
    key = ("fc", sid, pol, t)
    if key in st.derived:
        return st.derived[key]
    out = None
    if history_hours(st, sid, pol, t) >= MIN_HISTORY_H:
        out = {}
        for h in meta()["horizons"]:
            x = features(st, sid, pol, t, h)
            if x is None:
                out = None
                break
            ci = feature_names(pol, h).index(f"cams_{pol}")
            if meta()["serve"][pol][str(h)] == "cams" and not math.isnan(x[ci]):
                cv = x[ci]
                r = meta()["cams_ratio_quantiles"][pol][str(h)]
                out[h] = (cv * r[0], cv * r[1], cv * r[2])
                continue
            q = sorted(float(booster(pol, h, qq).predict(np.array([x]))[0]) for qq in (10, 50, 90))
            out[h] = (max(0.0, q[0]), max(0.0, q[1]), max(0.0, q[2]))
    with st.lock:
        st.derived[key] = out
    return out


def _cams_quantiles(st: Store, lat: float, lng: float, pol: str, t: datetime) -> dict[int, tuple[float, float, float]] | None:
    out = {}
    for h in meta()["horizons"]:
        c = _cell_value(st, st.cams_cells, st.cams, lat, lng, pol, t + timedelta(hours=h))
        if c is None:
            continue
        r = meta()["cams_ratio_quantiles"][pol][str(h)]
        out[h] = (c.value * r[0], c.value * r[1], c.value * r[2])
    return out or None


def _ward_station(st: Store, ward_id: str, pol: str, t: datetime) -> tuple[str, float] | None:
    w = geodata.ward(ward_id)
    with st.lock:
        metas = [m for m in st.stations.values() if m.kind == "reference" and m.health == "ok"]
    for d, m in sorted((haversine_km(w.lat, w.lng, m.lat, m.lng), m) for m in metas):
        if d > WARD_RADIUS_KM:
            break
        if history_hours(st, m.id, pol, t) >= MIN_HISTORY_H:
            return m.id, d
    return None


def _source(st: Store, kind: str, id: str, pol: str, t: datetime):  # noqa: A002
    """(quantiles by trained horizon, station id or None, distance km or None, method)."""
    if kind == "station":
        if id not in st.stations:
            return None
        q = station_quantiles(st, id, pol, t)
        if q:
            return q, id, 0.0, "model"
        m = st.stations[id]
        return _cams_quantiles(st, m.lat, m.lng, pol, t), None, None, "cams-fallback"
    w = geodata.ward(id)
    if w is None:
        return None
    pick = _ward_station(st, id, pol, t)
    if pick:
        q = station_quantiles(st, pick[0], pol, t)
        if q:
            return q, pick[0], pick[1], "model"
    return _cams_quantiles(st, w.lat, w.lng, pol, t), None, None, "cams-fallback"


def _pm_points(st, kind, id, pol, t):  # noqa: A002
    src = _source(st, kind, id, pol, t)
    if src is None or not src[0]:
        return None
    q, sid, dist, method = src
    pers = None
    if sid:
        pers = _hourly(st, sid, pol, t, 1).get(t)
    pts = []
    for h in POINT_HORIZONS:
        if h > max(q):
            continue
        lo, mid, hi = sorted(_interp(q, h))
        valid = t + timedelta(hours=h)
        lat, lng = (st.stations[sid].lat, st.stations[sid].lng) if sid else (
            (geodata.ward(id).lat, geodata.ward(id).lng) if kind == "ward" else (st.stations[id].lat, st.stations[id].lng))
        c = _cell_value(st, st.cams_cells, st.cams, lat, lng, pol, valid)
        pts.append(s.ForecastPoint(valid_at=clock.iso(valid), horizon_h=h, p10=round(lo, 1), p50=round(mid, 1), p90=round(hi, 1),
                                   cams=round(c.value, 1) if c else None, persistence=round(pers, 1) if pers is not None else None))
    return pts, sid, dist, method


def _naqi_points(st, kind, id, t):  # noqa: A002
    per, used = {}, None
    for pol in ("pm25", "pm10"):
        got = _pm_points(st, kind, id, pol, t)
        if got is None:
            return None
        per[pol] = got
        used = used or got
    past = {}
    for pol, (pts, sid, _, _) in per.items():
        past[pol] = _hourly(st, sid, pol, t, 24) if sid else {}
    out = []
    for i, h in enumerate(p.horizon_h for p in per["pm25"][0]):
        q = []
        for j in range(3):
            subs = []
            for pol, (pts, _, _, _) in per.items():
                fut = {t + timedelta(hours=p.horizon_h): (p.p10, p.p50, p.p90)[j] for p in pts}
                valid = t + timedelta(hours=h)
                window = [fut.get(valid - timedelta(hours=k), past[pol].get(valid - timedelta(hours=k))) for k in range(24)]
                window = [v for v in window if v is not None]
                if len(window) >= naqi.MIN_HOURS_24H:
                    subs.append(naqi.sub_index(pol, sum(window) / len(window)))
            if not subs:
                break
            q.append(round(max(subs)))
        if len(q) == 3:
            q.sort()
            out.append(s.ForecastPoint(valid_at=clock.iso(t + timedelta(hours=h)), horizon_h=h, p10=q[0], p50=q[1], p90=q[2]))
    return out, used[1], used[2], used[3]


def drivers(st: Store, sid: str, pol: str, t: datetime, h: int = 24, top: int = 5) -> list[s.Driver]:
    x = features(st, sid, pol, t, h)
    if x is None:
        return []
    contrib = booster(pol, h, 50).predict(np.array([x]), pred_contrib=True)[0][:-1]   # last column = expected value
    names = feature_names(pol, h)
    order = np.argsort(-np.abs(contrib))[:top]
    return [s.Driver(feature=names[i], impact=round(float(contrib[i]), 2)) for i in order]


def _inputs_stale(st: Store, kind: str, id: str, sid: str | None, t: datetime) -> bool:  # noqa: A002
    """True when the forecast was built from snapshot data (station readings or the CAMS cell)."""
    if sid:
        r = st.latest(sid, "pm25", t) or st.latest(sid, "pm10", t)
        if r is not None and r.provenance.stale:
            return True
    if kind == "ward":
        w = geodata.ward(id)
        lat, lng = w.lat, w.lng
    else:
        lat, lng = st.stations[id].lat, st.stations[id].lng
    c = _cell_value(st, st.cams_cells, st.cams, lat, lng, "pm25", t + timedelta(hours=1))
    return bool(c is not None and c.provenance.stale)


def forecast(st: Store, kind: str, id: str, pollutant: str, now: datetime | None = None,  # noqa: A002
             explain: bool = False) -> s.Forecast | None:
    if not available():
        return forecast_interim.forecast(st, kind, id, pollutant, now)
    t = hour_floor(now or clock.now())
    got = _naqi_points(st, kind, id, t) if pollutant == "naqi" else _pm_points(st, kind, id, pollutant, t)
    if not got or not got[0]:
        return None
    pts, sid, dist, method = got
    cov = {m["horizon_h"]: m["value"] for m in meta()["metrics"]
           if m["metric"] == "p10_p90_coverage" and m["model"] == f"forecast_{'pm25' if pollutant == 'naqi' else pollutant}"}
    if method == "model":
        cams_h = [h for h, v in meta()["serve"]["pm25" if pollutant == "naqi" else pollutant].items() if v == "cams"]
        note = (f"p10-p90 from quantile models; test-set coverage {min(cov.values()):.2f}-{max(cov.values()):.2f}; "
                "hourly points interpolated between trained horizons 1/6/12/24/48/72 h")
        if cams_h:
            note += f"; CAMS served at h={','.join(cams_h)} (model lost to CAMS there on the test set)"
        lineage = [meta()["version"], f"station:{sid}" + (f" ({dist:.1f} km)" if dist else "")]
        provider, resolution = meta()["version"], "station" if kind == "station" else "ward"
    else:
        note = ("CAMS fallback: under 36 h of station history (or no station within 10 km); CAMS bias-corrected with the "
                "observed/CAMS ratio quantiles of the test set")
        lineage = [meta()["version"], "cams-fallback", "open-meteo-cams"]
        provider, resolution = "open-meteo-cams", "grid-0.4deg"
    if pollutant == "naqi":
        note += "; NAQI from the PM2.5 and PM10 sub-indices only (24 h running means)"
    origin = "replay" if st.is_replay else "forecast"
    stale = _inputs_stale(st, kind, id, sid, t)
    if st.is_replay:
        provider = f"replay:{st.replay_episode}"
        lineage.append("replay: archived weather and CAMS after the virtual clock")
    p = pv.make(origin, provider, resolution, averaging_period="24h" if pollutant == "naqi" else "1h",
                uncertainty={"kind": "interval", "note": note}, lineage=lineage, generated_at=now or clock.now(), stale=stale)
    drv = drivers(st, sid, "pm25" if pollutant == "naqi" else pollutant, t) if (explain and sid and method == "model") else None
    return s.Forecast(target=s.ForecastTarget(kind=kind, id=id), pollutant=pollutant, issued_at=clock.iso(t),
                      model_version=meta()["version"] if method == "model" else f"{meta()['version']}+cams-fallback",
                      points=pts, drivers=drv or None, provenance=p)


def episodes(st: Store, now: datetime | None = None, min_probability: float = 0.10) -> list[s.Episode]:
    """A15: episode risk per ward from the NAQI forecast. Wards sharing a source station share its forecast."""
    t = hour_floor(now or clock.now())
    out, cache = [], {}
    for wid in geodata.wards():
        pick = _ward_station(st, wid, "pm25", t)
        key = pick[0] if pick else f"cams:{wid}"
        if key not in cache:
            cache[key] = forecast(st, "ward", wid, "naqi", t)
        fc = cache[key]
        if fc is None:
            continue
        ep = forecast_interim.episode(st, wid, t, fc.model_copy(update={"target": s.ForecastTarget(kind="ward", id=wid)}))
        if ep and ep.probability >= min_probability:
            out.append(ep.model_copy(update={"provenance": ep.provenance.model_copy(update={"uncertainty": s.Uncertainty(
                kind="interval", low=ep.provenance.uncertainty.low, high=ep.provenance.uncertainty.high,
                note="peak NAQI p10-p90; probability assumes a normal error within that band")})}))
    return sorted(out, key=lambda e: (-e.probability, e.ward_id))
