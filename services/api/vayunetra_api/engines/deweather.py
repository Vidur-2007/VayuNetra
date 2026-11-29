"""A16: weather-normalised (deweathered) ward series for B's verification (port `weather_normalised`).

For each hour: observed ward value (the A9 grid estimate at the ward centroid, as ward_series), the random-forest
prediction with that hour's actual weather, and predictions with 100 weather draws from the same month and IST hour
of 2019-2025 (ERA5, nearest point). Normalised = draw prediction + the hour's residual (observed - actual-weather
prediction); p10/p50/p90 over the draws. horizon_h is hours relative to now (<= 0); `observed` is the raw value.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta
from functools import lru_cache

import joblib
import numpy as np
import pandas as pd

from .. import geodata
from .. import provenance as pv
from .. import schemas as s
from ..core import clock
from ..core.config import MODELS_DIR, REPO_DIR
from ..geo import haversine_km
from ..store import Store, hour_floor

MODEL_DIR = MODELS_DIR / "deweather"
N_DRAWS = 100
IST = timedelta(hours=5, minutes=30)
POINTS = [(17.35, 78.30), (17.35, 78.50), (17.55, 78.28), (17.55, 78.50)]   # as ml/build_dataset.py


@lru_cache(maxsize=1)
def meta() -> dict:
    return json.loads((MODEL_DIR / "meta.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def model(pol: str):
    return joblib.load(MODEL_DIR / f"{pol}.joblib")


def read_era5_points() -> pd.DataFrame:
    """ERA5 points history. Parquet when a parquet engine is installed (dev); else the identical csv.gz copy
    (the Vercel deployment omits pyarrow; scripts/export_runtime_history.py writes and checks the copy)."""
    hist = REPO_DIR / "data" / "history"
    try:
        return pd.read_parquet(hist / "era5_points.parquet")
    except ImportError:
        w = pd.read_csv(hist / "era5_points.csv.gz", parse_dates=["hour"])
        w["hour"] = w["hour"].astype("datetime64[ns, UTC]")
        return w


@lru_cache(maxsize=1)
def weather_pool() -> pd.DataFrame:
    w = read_era5_points().dropna()
    rad = np.radians(w["w_wd"])
    w["w_u"], w["w_v"] = -w["w_ws"] * np.sin(rad), -w["w_ws"] * np.cos(rad)
    ist = w["hour"] + pd.Timedelta(hours=5, minutes=30)
    w["month"], w["hour_ist"] = ist.dt.month, ist.dt.hour
    return w


@lru_cache(maxsize=1)
def _stations() -> list[dict]:
    return json.loads((REPO_DIR / "data" / "history" / "stations.json").read_text(encoding="utf-8"))["stations"]


def _nearest_station_code(lat: float, lng: float) -> int:
    st = min(_stations(), key=lambda x: haversine_km(lat, lng, x["lat"], x["lng"]))
    return meta()["stations"][st["id"]]


def _nearest_point(lat: float, lng: float) -> int:
    return min(range(len(POINTS)), key=lambda k: math.hypot(lat - POINTS[k][0], (lng - POINTS[k][1]) * 0.95))


def weather_normalised(st: Store, ward_id: str, pollutant: str, hours: int, observed: list[s.Reading]) -> list[s.ForecastPoint]:
    if pollutant not in ("pm25", "pm10"):
        raise LookupError(f"weather normalisation is trained for pm25 and pm10, not {pollutant!r}")
    w = geodata.ward(ward_id)
    code = _nearest_station_code(w.lat, w.lng)
    pool = weather_pool()
    pool = pool[pool["point"] == _nearest_point(w.lat, w.lng)]
    epoch = pd.Timestamp(meta()["epoch"])
    weather_cols = meta()["weather"]
    feats = meta()["features"]
    now = hour_floor(clock.now())
    rows, index = [], []
    rng = np.random.default_rng(0)
    from ..backends import weather_at
    for r in observed:
        t = clock.parse(r.provenance.observed_at)
        wx = weather_at(st, w.lat, w.lng, t, max_age_h=2)
        if wx is None:
            continue
        rad = math.radians(wx.wind_dir_deg)
        actual = {"w_temp": wx.temp_c, "w_rh": wx.rh, "w_ws": wx.wind_speed_ms, "w_u": -wx.wind_speed_ms * math.sin(rad),
                  "w_v": -wx.wind_speed_ms * math.cos(rad), "w_blh": wx.blh_m if wx.blh_m is not None else np.nan,
                  "w_precip": wx.precip_mm or 0.0}
        ist = t + IST
        time_f = {"trend_days": (pd.Timestamp(t) - epoch).total_seconds() / 86400, "hour_ist": ist.hour,
                  "weekday": ist.weekday(), "doy": ist.timetuple().tm_yday, "station": code}
        same = pool[(pool["month"] == ist.month) & (pool["hour_ist"] == ist.hour)]
        draws = same.iloc[rng.choice(len(same), size=min(N_DRAWS, len(same)), replace=len(same) < N_DRAWS)]
        block = pd.DataFrame([{**actual, **time_f}] + [{**{c: d[c] for c in weather_cols}, **time_f} for _, d in draws.iterrows()])
        rows.append(block[feats])
        index.append((t, r.value, len(block)))
    if not rows:
        return []
    allx = pd.concat(rows, ignore_index=True)
    if allx["w_blh"].isna().any():
        allx["w_blh"] = allx["w_blh"].fillna(pool["w_blh"].median())
    pred = model(pollutant).predict(allx)
    out, k = [], 0
    for t, obs, n in index:
        block = pred[k:k + n]
        k += n
        norm = block[1:] + (obs - block[0])
        lo, mid, hi = (float(max(0.0, np.quantile(norm, q))) for q in (0.1, 0.5, 0.9))
        out.append(s.ForecastPoint(valid_at=clock.iso(t), horizon_h=round((t - now).total_seconds() / 3600, 1),
                                   p10=round(lo, 1), p50=round(mid, 1), p90=round(hi, 1), observed=round(obs, 1)))
    return out


def provenance_for(st: Store) -> s.Provenance:
    return pv.make("replay" if st.is_replay else "modelled", f"replay:{st.replay_episode}" if st.is_replay else meta()["version"],
                   "ward", averaging_period="1h", lineage=[meta()["version"], meta()["method"]],
                   uncertainty={"kind": "interval", "note": f"p10-p90 over {N_DRAWS} weather draws; OOB R^2 {meta()['oob_r2']}"})
