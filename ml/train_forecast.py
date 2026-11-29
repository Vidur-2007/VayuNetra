"""A12 + A13: LightGBM quantile forecasts (p10/p50/p90) for PM2.5 and PM10, evaluated against persistence and CAMS.

Split (chronological by issue time, never random):
  train  2019-01-01 .. 2023-12-31   (2020 lockdown 25 Mar - 31 May removed: atypical emissions)
  valid  2024-01-01 .. 2024-06-30   (early stopping only)
  test   2024-07-01 .. 2025-12-31   (no lockdown months; includes Diwali 2024 and 2025)
Features at the issue time t: target lags 0,1,2,3,6,12,24,48 h, 6/24 h rolling mean, 24 h rolling std, the other PM
fraction, NO2, CO, O3, station. At the valid time t+h: weather (ERA5), CAMS PM, IST hour, weekday, month, festival
flags (Diwali, Bhogi, Holi, New Year, Dussehra). Valid-time weather and CAMS are archived values, i.e. closer to an
analysis than to a forecast issued h hours earlier: this flatters both the model and the CAMS baseline, and is
stated in model_metrics' split text.
Outputs: ml/models/forecast/<pol>_h<h>_q<q>.txt.gz and ml/models/forecast/metrics.json (model_metrics rows, the
per-horizon serve decision, CAMS error ratios for CAMS-served intervals, feature list, global importances).

Usage (from repo root):  services/api/.venv/Scripts/python ml/train_forecast.py
"""
from __future__ import annotations

import gzip
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "data" / "history" / "panel.parquet"
OUT = ROOT / "ml" / "models" / "forecast"
VERSION = "vayunetra-forecast@v1"
POLLUTANTS = ("pm25", "pm10")
HORIZONS = (1, 6, 12, 24, 48, 72)
QUANTILES = (0.1, 0.5, 0.9)
LAGS = (0, 1, 2, 3, 6, 12, 24, 48)
ISSUE_EVERY_H = 3
TRAIN_END, VALID_END, TEST_END = "2024-01-01", "2024-07-01", "2026-01-01"
LOCKDOWN = ("2020-03-25", "2020-06-01")
SPLIT_TEXT = ("test 2024-07..2025-12, chronological (train 2019-2023 excl. 2020 lockdown, valid 2024-H1); "
              "valid-time weather and CAMS are archived values")

FESTIVALS = {  # IST dates (night events also flag the following early morning via the IST date of t+h - 6 h)
    "diwali": ["2019-10-27", "2020-11-14", "2021-11-04", "2022-10-24", "2023-11-12", "2024-10-31", "2025-10-20", "2026-11-08"],
    "bhogi": ["2019-01-14", "2020-01-14", "2021-01-13", "2022-01-13", "2023-01-14", "2024-01-14", "2025-01-13", "2026-01-13"],
    "holi": ["2019-03-21", "2020-03-10", "2021-03-29", "2022-03-18", "2023-03-08", "2024-03-25", "2025-03-14", "2026-03-04"],
    "dussehra": ["2019-10-08", "2020-10-25", "2021-10-15", "2022-10-05", "2023-10-24", "2024-10-12", "2025-10-02", "2026-10-20"],
    "new_year": [f"{y}-12-31" for y in range(2018, 2027)],
}
IST = pd.Timedelta(hours=5, minutes=30)
PARAMS = dict(n_estimators=500, learning_rate=0.05, num_leaves=31, min_child_samples=200, subsample=0.8, subsample_freq=1,
              colsample_bytree=0.8, verbose=-1)


def festival_frame(valid: pd.Series) -> pd.DataFrame:
    """1 when the festival night/day covers the valid hour (IST date of t+h-6h, so the night runs to 06:00 IST)."""
    day = (valid + IST - pd.Timedelta(hours=6)).dt.strftime("%Y-%m-%d")
    return pd.DataFrame({f"fest_{k}": day.isin(set(v)).astype(np.int8) for k, v in FESTIVALS.items()}, index=valid.index)


def complete_hours(panel: pd.DataFrame) -> pd.DataFrame:
    parts = []
    for sid, g in panel.groupby("station_id"):
        g = g.set_index("hour").sort_index()
        g = g.reindex(pd.date_range(g.index.min(), g.index.max(), freq="h", tz="UTC"))
        g["station_id"] = sid
        parts.append(g.rename_axis("hour").reset_index())
    return pd.concat(parts, ignore_index=True)


def issue_features(g: pd.DataFrame, target: str) -> pd.DataFrame:
    other = "pm10" if target == "pm25" else "pm25"
    f = pd.DataFrame(index=g.index)
    x = g[target]
    for k in LAGS:
        f[f"{target}_lag{k}"] = x.shift(k)
    f[f"{target}_mean6"] = x.rolling(6, min_periods=3).mean()
    f[f"{target}_mean24"] = x.rolling(24, min_periods=12).mean()
    f[f"{target}_std24"] = x.rolling(24, min_periods=12).std()
    f[f"{other}_lag0"] = g[other]
    f[f"{other}_mean24"] = g[other].rolling(24, min_periods=12).mean()
    for gas in ("no2", "co", "o3"):
        f[f"{gas}_lag0"] = g[gas] if gas in g else np.nan
    f["w_ws_t0"] = g["w_ws"]
    f["w_blh_t0"] = g["w_blh"]
    return f


def horizon_frame(full: pd.DataFrame, target: str, h: int, codes: dict[str, int]) -> pd.DataFrame:
    frames = []
    for sid, g in full.groupby("station_id"):
        g = g.reset_index(drop=True)
        f = issue_features(g, target)
        f["station"] = codes[sid]
        f["issue"] = g["hour"]
        valid = g["hour"] + pd.Timedelta(hours=h)
        f["valid"] = valid
        ahead = g.shift(-h)
        for c in ("w_temp", "w_rh", "w_ws", "w_blh", "w_precip"):
            f[c] = ahead[c]
        rad = np.radians(ahead["w_wd"])
        f["w_u"], f["w_v"] = -ahead["w_ws"] * np.sin(rad), -ahead["w_ws"] * np.cos(rad)
        f[f"cams_{target}"] = ahead[f"cams_{target}"]
        ist = valid + IST
        f["hour_ist"], f["weekday"], f["month"] = ist.dt.hour, ist.dt.weekday, ist.dt.month
        f = f.join(festival_frame(valid))
        f["y"] = ahead[target]
        f["persistence"] = g[target]
        frames.append(f[g["hour"].dt.hour % ISSUE_EVERY_H == 0])
    df = pd.concat(frames, ignore_index=True)
    return df[df["y"].notna() & df[f"{target}_lag0"].notna()]


def feature_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c not in ("issue", "valid", "y", "persistence")]


def scores(pred: np.ndarray, y: np.ndarray) -> dict[str, float]:
    e = pred - y
    return {"mae": float(np.mean(np.abs(e))), "rmse": float(np.sqrt(np.mean(e ** 2))), "bias": float(np.mean(e))}


def main() -> None:
    t_start = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    full = complete_hours(pd.read_parquet(PANEL))
    codes = {sid: i for i, sid in enumerate(sorted(full["station_id"].unique()))}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    metrics, serve, cams_ratio, importances, per_station = [], {}, {}, {}, {}
    features: list[str] = []
    feature_lists: dict[str, list[str]] = {}
    for pol in POLLUTANTS:
        serve[pol], cams_ratio[pol], per_station[pol] = {}, {}, {}
        for h in HORIZONS:
            df = horizon_frame(full, pol, h, codes)
            lock = (df["issue"] >= LOCKDOWN[0]) & (df["issue"] < LOCKDOWN[1])
            tr = df[(df["issue"] < TRAIN_END) & ~lock]
            va = df[(df["issue"] >= TRAIN_END) & (df["issue"] < VALID_END)]
            te = df[(df["issue"] >= VALID_END) & (df["valid"] < TEST_END)]
            features = feature_columns(df)
            feature_lists[pol] = features
            preds = {}
            for q in QUANTILES:
                m = lgb.LGBMRegressor(objective="quantile", alpha=q, **PARAMS)
                m.fit(tr[features], tr["y"], eval_set=[(va[features], va["y"])], categorical_feature=["station"],
                      callbacks=[lgb.early_stopping(40, verbose=False)])
                preds[q] = m.predict(te[features], num_iteration=m.best_iteration_)
                with gzip.open(OUT / f"{pol}_h{h}_q{int(q * 100)}.txt.gz", "wt", encoding="utf-8") as fh:
                    fh.write(m.booster_.model_to_string(num_iteration=m.best_iteration_))
                if q == 0.5:
                    gain = m.booster_.feature_importance("gain")
                    importances[f"{pol}_h{h}"] = sorted(zip(features, (gain / gain.sum()).round(4).tolist()),
                                                        key=lambda x: -x[1])[:10]
            p10, p50, p90 = np.sort(np.vstack([preds[q] for q in QUANTILES]), axis=0)  # no quantile crossing
            y = te["y"].to_numpy()
            model = scores(p50, y)
            pers = scores(te["persistence"].to_numpy(), y)
            has_cams = te[f"cams_{pol}"].notna().to_numpy()
            cams = scores(te[f"cams_{pol}"].to_numpy()[has_cams], y[has_cams])
            model_on_cams = scores(p50[has_cams], y[has_cams])
            coverage = float(np.mean((y >= p10) & (y <= p90)))
            name = f"forecast_{pol}"
            for metric in ("mae", "rmse", "bias"):
                metrics.append({"model": name, "version": VERSION, "metric": metric, "horizon_h": h, "value": round(model[metric], 2),
                                "baseline": {"name": "persistence", "value": round(pers[metric], 2)}, "split": SPLIT_TEXT, "computed_at": now})
                metrics.append({"model": name, "version": VERSION, "metric": metric, "horizon_h": h,
                                "value": round(model_on_cams[metric], 2), "baseline": {"name": "cams", "value": round(cams[metric], 2)},
                                "split": SPLIT_TEXT, "computed_at": now})
            metrics.append({"model": name, "version": VERSION, "metric": "p10_p90_coverage", "horizon_h": h,
                            "value": round(coverage, 3), "split": SPLIT_TEXT, "computed_at": now})
            serve[pol][str(h)] = "cams" if model_on_cams["mae"] > cams["mae"] else "model"
            ratio = y[has_cams] / np.maximum(te[f"cams_{pol}"].to_numpy()[has_cams], 1.0)
            cams_ratio[pol][str(h)] = [round(float(np.quantile(ratio, q)), 3) for q in QUANTILES]
            per_station[pol][str(h)] = {sid: round(float(np.mean(np.abs(p50[te["station"].to_numpy() == c] - y[te["station"].to_numpy() == c]))), 2)
                                        for sid, c in codes.items() if np.any(te["station"].to_numpy() == c)}
            print(f"{pol} h={h:>2}: n_train={len(tr):,} n_test={len(te):,}  MAE model {model['mae']:.1f} | persistence "
                  f"{pers['mae']:.1f} | CAMS {cams['mae']:.1f} (model on CAMS rows {model_on_cams['mae']:.1f})  "
                  f"coverage {coverage:.2f}  -> serve {serve[pol][str(h)]}")
    doc = {"version": VERSION, "trained_at": now, "split": SPLIT_TEXT, "horizons": list(HORIZONS), "quantiles": list(QUANTILES),
           "features": feature_lists, "stations": codes, "festivals": FESTIVALS, "serve": serve, "cams_ratio_quantiles": cams_ratio,
           "importance": importances, "per_station_mae": per_station, "metrics": metrics}
    (OUT / "metrics.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8", newline="\n")
    size = sum(p.stat().st_size for p in OUT.glob("*.gz")) / 2**20
    print(f"done in {time.time() - t_start:.0f}s; models {size:.1f} MB")


if __name__ == "__main__":
    main()
