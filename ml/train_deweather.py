"""A16: random-forest deweathering models (Grange & Carslaw style) for PM2.5 and PM10.

model    concentration ~ weather (temp, RH, wind u/v, speed, boundary layer, rain) + time (trend, IST hour, weekday,
         day of year) + station, RandomForestRegressor trained on the panel (subsampled, chronological up to 2025).
serving  engines/deweather.py re-predicts each hour with weather drawn from that month's and hour's history (all years)
         and adds the hour's residual, giving the weather-normalised series with a p10-p90 band over the draws.
Outputs: ml/models/deweather/<pol>.joblib, ml/models/deweather/meta.json (features, station codes, OOB R^2).

Usage (from repo root):  services/api/.venv/Scripts/python ml/train_deweather.py
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "data" / "history" / "panel.parquet"
OUT = ROOT / "ml" / "models" / "deweather"
EPOCH = pd.Timestamp("2019-01-01", tz="UTC")
IST = pd.Timedelta(hours=5, minutes=30)
FEATURES = ["w_temp", "w_rh", "w_ws", "w_u", "w_v", "w_blh", "w_precip", "trend_days", "hour_ist", "weekday", "doy", "station"]
WEATHER = ["w_temp", "w_rh", "w_ws", "w_u", "w_v", "w_blh", "w_precip"]


def frame(panel: pd.DataFrame, codes: dict[str, int]) -> pd.DataFrame:
    df = panel.copy()
    rad = np.radians(df["w_wd"])
    df["w_u"], df["w_v"] = -df["w_ws"] * np.sin(rad), -df["w_ws"] * np.cos(rad)
    ist = df["hour"] + IST
    df["trend_days"] = (df["hour"] - EPOCH).dt.total_seconds() / 86400
    df["hour_ist"], df["weekday"], df["doy"] = ist.dt.hour, ist.dt.weekday, ist.dt.dayofyear
    df["station"] = df["station_id"].map(codes)
    return df


def main() -> None:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    panel = pd.read_parquet(PANEL)
    codes = {sid: i for i, sid in enumerate(sorted(panel["station_id"].unique()))}
    df = frame(panel, codes)
    oob = {}
    for pol in ("pm25", "pm10"):
        d = df.dropna(subset=[pol] + WEATHER)
        d = d.sample(n=min(150_000, len(d)), random_state=0)
        rf = RandomForestRegressor(n_estimators=60, max_depth=12, min_samples_leaf=40, max_features=0.5, oob_score=True,
                                   n_jobs=-1, random_state=0)
        rf.fit(d[FEATURES], d[pol])
        oob[pol] = round(float(rf.oob_score_), 3)
        joblib.dump(rf, OUT / f"{pol}.joblib", compress=3)
        print(f"{pol}: n={len(d):,} OOB R^2 {oob[pol]}  {(OUT / f'{pol}.joblib').stat().st_size / 2**20:.1f} MB")
    meta = {"version": "vayunetra-deweather@v1", "trained_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "features": FEATURES, "weather": WEATHER, "stations": codes, "epoch": str(EPOCH), "oob_r2": oob,
            "method": "random forest on weather + time; weather resampled from same month and IST hour, all years"}
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
