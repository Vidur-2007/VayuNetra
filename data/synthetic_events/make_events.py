"""Generate labelled synthetic pollution events for training the attribution classifier (Part B, B3).

Each event is a row of the 27 features that engines/evidence.feature_vector computes from real tool data,
plus its true source category. Distributions encode published source signatures (PM2.5/PM10 ratio, CO/NO2/SO2
co-rise, timing, wind, land use, fires, citizen reports) with deliberate overlap, sensor noise, missing values
(as NaN, like a station without SO2) and 6 % label noise, so the classifier cannot be perfect.

Everything here is SYNTHETIC. Metrics computed on it are labelled split='synthetic_test'.
Run:  python data/synthetic_events/make_events.py   (writes events.csv next to this file)
"""
from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "services" / "intel"))
from vayunetra_intel.engines.evidence import FEATURES  # noqa: E402

CATEGORIES = ["traffic", "construction_dust", "industry", "waste_burning", "biomass_burning", "road_dust",
              "natural_dust", "regional_transport", "household", "other"]
# class mix: urban Hyderabad events are mostly traffic/dust/burning; festival and natural dust are rarer
MIX = {"traffic": 0.17, "construction_dust": 0.13, "industry": 0.09, "waste_burning": 0.12, "biomass_burning": 0.09,
       "road_dust": 0.11, "natural_dust": 0.06, "regional_transport": 0.09, "household": 0.07, "other": 0.07}
N = 3000
SEED = 20251020


def _hour(rng, peaks: list[tuple[float, float]], uniform=0.15) -> float:
    if rng.random() < uniform:
        return rng.uniform(0, 24)
    mu, sd = peaks[rng.integers(len(peaks))]
    return float(rng.normal(mu, sd) % 24)


def _clip(x, lo, hi):
    return float(min(hi, max(lo, x)))


def sample(cat: str, rng: np.random.Generator) -> dict:
    n = rng.normal
    pois = rng.poisson
    f: dict[str, float] = {}
    # defaults: a background urban event
    ratio, pm25, pm10, no2, co, so2 = n(0.55, 0.08), n(1.9, 0.4), n(1.8, 0.4), n(1.15, 0.15), n(1.15, 0.15), n(1.05, 0.12)
    hour = rng.uniform(0, 24)
    wind, rh, traj, regional = n(2.2, 0.8), n(60, 12), n(14, 6), rng.beta(2, 5)
    cons, ind, roads = pois(0.4), pois(0.25), pois(1.0)
    fires_near, fires_up = pois(0.15), 0
    burn, smoke, dust = pois(0.1), pois(0.1), pois(0.1)
    traffic = n(1.0, 0.15)
    fw = bonfire = 0.0
    blh_low = float(rng.random() < 0.3)

    if cat == "traffic":
        ratio, no2, co = n(0.63, 0.07), n(1.65, 0.3), n(1.45, 0.25)
        hour = _hour(rng, [(9.0, 1.0), (19.0, 1.2)])
        traffic, roads = n(1.35, 0.2), pois(2.2)
    elif cat == "construction_dust":
        ratio, pm10, pm25 = n(0.36, 0.07), n(2.5, 0.5), n(1.6, 0.3)
        hour = _hour(rng, [(12.0, 3.0)])
        cons, dust = pois(1.8) + (rng.random() < 0.8), pois(0.5)
    elif cat == "industry":
        ratio, so2, no2 = n(0.55, 0.08), n(2.2, 0.5), n(1.3, 0.2)
        ind = pois(1.3) + (rng.random() < 0.85)
    elif cat == "waste_burning":
        ratio, co = n(0.72, 0.07), n(1.55, 0.3)
        hour = _hour(rng, [(21.0, 2.0), (6.5, 1.5)])
        burn, smoke = pois(1.3), pois(0.8)
        fires_near = pois(0.2)
    elif cat == "biomass_burning":
        ratio, co = n(0.76, 0.06), n(1.85, 0.35)
        fires_near = pois(2.0) + (rng.random() < 0.7)
        fires_up = int(min(fires_near, pois(1.5) + (rng.random() < 0.65)))
        traj, burn = n(25, 10), pois(0.4)
        bonfire = float(rng.random() < 0.12)
    elif cat == "road_dust":
        ratio, pm10 = n(0.4, 0.07), n(2.1, 0.4)
        wind, roads, traffic = n(3.2, 0.9), pois(2.5) + 1, n(1.15, 0.2)
        hour = _hour(rng, [(10.0, 3.0), (17.0, 2.0)])
    elif cat == "natural_dust":
        ratio, pm10, pm25 = n(0.3, 0.06), n(2.8, 0.6), n(1.6, 0.3)
        wind, rh, traj, regional = n(6.5, 1.5), n(32, 8), n(45, 15), rng.beta(5, 2)
        hour = _hour(rng, [(14.0, 3.0)])
    elif cat == "regional_transport":
        ratio, regional, traj, wind = n(0.6, 0.08), rng.beta(6, 2), n(55, 20), n(3.6, 1.0)
        co, no2 = n(1.2, 0.15), n(1.05, 0.1)
        cons, roads = pois(0.3), pois(0.8)
    elif cat == "household":
        ratio, co = n(0.71, 0.06), n(1.35, 0.2)
        hour = _hour(rng, [(6.0, 1.0), (20.5, 1.5)])
        wind, blh_low, traj = n(0.9, 0.4), float(rng.random() < 0.75), n(7, 3)
        smoke = pois(0.3)
    elif cat == "other":                                   # festival fireworks
        ratio, co, so2 = n(0.79, 0.05), n(1.9, 0.35), n(1.6, 0.35)
        hour = _hour(rng, [(22.0, 1.5)], uniform=0.05)
        fw = float(rng.random() < 0.8)
        wind, blh_low, traj = n(0.8, 0.4), float(rng.random() < 0.7), n(6, 3)
        smoke = pois(1.0)

    # random background festivals and reports (confounders)
    if rng.random() < 0.03:
        fw = 1.0
    if rng.random() < 0.02:
        bonfire = 1.0
    f["ratio_pm"] = _clip(ratio, 0.1, 0.95)
    f["pm25_rise"], f["pm10_rise"] = _clip(pm25, 1.0, 6), _clip(pm10, 1.0, 6)
    f["no2_rise"], f["co_rise"], f["so2_rise"] = _clip(no2, 0.6, 4), _clip(co, 0.6, 4), _clip(so2, 0.6, 5)
    f["hour_sin"], f["hour_cos"] = math.sin(2 * math.pi * hour / 24), math.cos(2 * math.pi * hour / 24)
    f["rush_hour"] = float(8 <= hour < 11 or 17 <= hour < 21)
    f["night"] = float(hour >= 22 or hour < 5)
    f["wind_speed"] = _clip(wind, 0.1, 15)
    f["calm_frac"] = _clip(1.0 - f["wind_speed"] / 2.0 + n(0, 0.1), 0, 1)
    f["blh_low"] = blh_low
    f["rh"] = _clip(rh, 10, 100)
    f["traj_km"] = _clip(traj, 0.5, 150)
    f["regional_frac"] = _clip(regional, 0, 1)
    f["construction_upwind"], f["industrial_upwind"], f["roads_major"] = float(cons), float(ind), float(roads)
    f["fires_upwind"], f["fires_near"] = float(fires_up), float(max(fires_near, fires_up))
    f["citizen_burning"], f["citizen_smoke"], f["citizen_dust"] = float(burn), float(smoke), float(dust)
    f["traffic_ratio"] = _clip(traffic, 0.3, 2.5)
    f["festival_fireworks"], f["festival_bonfire"] = fw, bonfire

    # missing data, like real deployments (no SO2/NO2 analyser, no regional stations, traffic sim off)
    for k, p in (("so2_rise", 0.15), ("no2_rise", 0.1), ("co_rise", 0.1), ("pm10_rise", 0.05), ("ratio_pm", 0.05),
                 ("regional_frac", 0.2), ("traffic_ratio", 0.1), ("rh", 0.05)):
        if rng.random() < p:
            f[k] = math.nan
    return f


def generate(n: int = N, seed: int = SEED) -> list[dict]:
    rng = np.random.default_rng(seed)
    cats = list(MIX)
    p = np.array([MIX[c] for c in cats])
    rows = []
    for i in range(n):
        true = cats[rng.choice(len(cats), p=p / p.sum())]
        row = sample(true, rng)
        label = true if rng.random() > 0.06 else cats[rng.integers(len(cats))]   # 6 % label noise
        rows.append({"event_id": f"syn_{i:05d}", **{k: row[k] for k in FEATURES}, "label": label})
    return rows


def main(path: Path = HERE / "events.csv") -> Path:
    rows = generate()
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["event_id", *FEATURES, "label"])
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if isinstance(v, float) and math.isnan(v) else (round(v, 4) if isinstance(v, float) else v))
                        for k, v in r.items()})
    print(f"wrote {len(rows)} synthetic events to {path}")
    return path


if __name__ == "__main__":
    main()
