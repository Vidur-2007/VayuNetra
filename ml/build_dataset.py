"""A11: training panel = CPCB station history (fetch_cpcb.py) + ERA5 weather + CAMS history -> data/history/panel.parquet.

One row per (station, hour) with pollutants, weather and CAMS PM at that hour. Feature engineering per horizon
happens in train_forecast.py (lags are taken there, at issue time only, so nothing from the future leaks).

  weather  Open-Meteo archive (ERA5), 4 points around the city; each station takes the nearest point
  cams     Open-Meteo air-quality history (CAMS global), same 4 points; available from Aug 2022 only (NaN before)

Usage (from repo root):  services/api/.venv/Scripts/python ml/build_dataset.py
"""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import httpx
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
HIST = ROOT / "data" / "history"
YEARS = range(2019, 2026)
POINTS = [(17.35, 78.30), (17.35, 78.50), (17.55, 78.28), (17.55, 78.50)]
WEATHER_VARS = ["temperature_2m", "relative_humidity_2m", "wind_speed_10m", "wind_direction_10m",
                "boundary_layer_height", "precipitation"]
CAMS_FROM = "2022-08-01"
UA = {"User-Agent": "vayunetra-build-dataset/0.1"}


def _get(url: str, params: dict) -> list[dict]:
    for attempt in range(5):
        r = httpx.get(url, params=params, headers=UA, timeout=300)
        if r.status_code == 200:
            j = r.json()
            return j if isinstance(j, list) else [j]
        print(f"  HTTP {r.status_code}: {r.text[:120]}; retry in {20 * (attempt + 1)} s")
        time.sleep(20 * (attempt + 1))
    raise RuntimeError(f"failed: {url}")


def _frame(locs: list[dict], variables: list[str], rename: dict[str, str]) -> pd.DataFrame:
    rows = []
    for k, loc in enumerate(locs):
        h = loc["hourly"]
        d = pd.DataFrame({"hour": pd.to_datetime(h["time"]).tz_localize("UTC"), "point": k})
        for v in variables:
            d[rename.get(v, v)] = h.get(v)
        rows.append(d)
    return pd.concat(rows, ignore_index=True)


def weather() -> pd.DataFrame:
    path = HIST / "era5_points.parquet"
    if path.exists():
        return pd.read_parquet(path)
    parts = []
    for y in YEARS:
        print(f"weather {y}")
        locs = _get("https://archive-api.open-meteo.com/v1/archive", {
            "latitude": ",".join(str(p[0]) for p in POINTS), "longitude": ",".join(str(p[1]) for p in POINTS),
            "start_date": f"{y}-01-01", "end_date": f"{y}-12-31", "hourly": ",".join(WEATHER_VARS),
            "wind_speed_unit": "ms", "timezone": "GMT"})
        parts.append(_frame(locs, WEATHER_VARS, {"temperature_2m": "w_temp", "relative_humidity_2m": "w_rh",
                                                 "wind_speed_10m": "w_ws", "wind_direction_10m": "w_wd",
                                                 "boundary_layer_height": "w_blh", "precipitation": "w_precip"}))
        time.sleep(2)
    df = pd.concat(parts, ignore_index=True)
    df.to_parquet(path, index=False)
    return df


def cams() -> pd.DataFrame:
    path = HIST / "cams_points.parquet"
    if path.exists():
        return pd.read_parquet(path)
    parts = []
    for start, end in (("2022-08-01", "2022-12-31"), ("2023-01-01", "2023-12-31"), ("2024-01-01", "2024-12-31"),
                       ("2025-01-01", "2025-12-31")):
        print(f"cams {start}..{end}")
        locs = _get("https://air-quality-api.open-meteo.com/v1/air-quality", {
            "latitude": ",".join(str(p[0]) for p in POINTS), "longitude": ",".join(str(p[1]) for p in POINTS),
            "start_date": start, "end_date": end, "hourly": "pm2_5,pm10", "timezone": "GMT"})
        parts.append(_frame(locs, ["pm2_5", "pm10"], {"pm2_5": "cams_pm25", "pm10": "cams_pm10"}))
        time.sleep(2)
    df = pd.concat(parts, ignore_index=True)
    df.to_parquet(path, index=False)
    return df


def nearest_point(lat: float, lng: float) -> int:
    return min(range(len(POINTS)), key=lambda k: math.hypot(lat - POINTS[k][0], (lng - POINTS[k][1]) * 0.95))


def build() -> pd.DataFrame:
    stations = json.loads((HIST / "stations.json").read_text(encoding="utf-8"))["stations"]
    point = {s["id"]: nearest_point(s["lat"], s["lng"]) for s in stations}
    hist = pd.concat([pd.read_parquet(HIST / f"cpcb_hyderabad_{y}.parquet") for y in YEARS], ignore_index=True)
    hist = hist[hist["station_id"].isin(point)]
    # the IST->UTC shift puts each year file's first and last 15-min samples in the same UTC hour (18:00 on 31 Dec):
    # merge those duplicate station-hours (means of values, sums of counts)
    value_cols = [c for c in hist.columns if c not in ("station_id", "station_name", "hour") and not c.startswith("n_")]
    count_cols = [c for c in hist.columns if c.startswith("n_")]
    hist = (hist.groupby(["station_id", "hour"], as_index=False)
                .agg({**{c: "mean" for c in value_cols}, **{c: "sum" for c in count_cols}, "station_name": "first"}))
    hist["point"] = hist["station_id"].map(point)
    panel = hist.merge(weather(), on=["hour", "point"], how="left").merge(cams(), on=["hour", "point"], how="left")
    panel = panel.sort_values(["station_id", "hour"]).reset_index(drop=True)
    panel.to_parquet(HIST / "panel.parquet", index=False)
    cov = panel.groupby(panel["hour"].dt.year)["pm25"].apply(lambda s: s.notna().mean()).round(2).to_dict()
    print(f"panel: {len(panel):,} rows, {panel['station_id'].nunique()} stations, PM2.5 completeness by year {cov}")
    return panel


if __name__ == "__main__":
    build()
    sys.exit(0)
