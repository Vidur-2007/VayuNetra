"""A18: evaluate the anomaly engine and the episode forecast on real CPCB history -> ml/models/evaluation.json.

Anomaly engine (engines/anomaly.py), 30 four-day windows sampled from 2025 (72 h baseline + 24 h scanned):
  positive   the window with an injected realistic spike (x3-x6 of baseline, 3-6 h) at one reference station and,
             attenuated, at its nearest neighbour; a hit = an event within the spike hours.
  negative   the same window without injection, and with injected sensor faults on one station (PM flatline then
             step, PM2.5 > PM10 glitch, CO-only glitch); any event = false alarm.
  -> precision and recall on these labelled cases; events per station-day on the clean (unlabelled) history.
Episode forecast (engines/forecast.py), test period 2024-07 .. 2025-12, every 4th day at 06:30 UTC, per station:
  forecast P(NAQI > 200 within 24 h) vs observed (24 h running-mean PM2.5/PM10 sub-index > 200 within 24 h)
  -> precision and recall at P >= 0.5, Brier score, base rate.

Usage (from repo root):  services/api/.venv/Scripts/python ml/evaluate_detectors.py
"""
from __future__ import annotations

import json
import random
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api"))

from vayunetra_api import geodata  # noqa: E402
from vayunetra_api import provenance as pv  # noqa: E402
from vayunetra_api import schemas as s  # noqa: E402
from vayunetra_api.engines import anomaly, forecast, forecast_interim, health, naqi  # noqa: E402
from vayunetra_api.geo import haversine_km  # noqa: E402
from vayunetra_api.store import Cell, GridValue, StationMeta, Store  # noqa: E402

HIST = ROOT / "data" / "history"
OUT = ROOT / "ml" / "models" / "evaluation.json"
POINTS = [(17.35, 78.30), (17.35, 78.50), (17.55, 78.28), (17.55, 78.50)]
POLS = ("pm25", "pm10", "no2", "so2", "co", "o3", "nh3")
UNIT = {"co": "mg/m3"}
VERSION_A, VERSION_E = "vayunetra-anomaly@v1", "vayunetra-forecast@v1"


def load():
    panel = pd.read_parquet(HIST / "panel.parquet")
    stations = {x["id"]: x for x in json.loads((HIST / "stations.json").read_text(encoding="utf-8"))["stations"]}
    return panel, stations


def build_store(panel_by_station, stations, cams, t0, t1) -> Store:
    st = Store("eval")
    for sid, g in panel_by_station.items():
        m = stations[sid]
        g = g[(g["hour"] >= t0) & (g["hour"] <= t1)]
        if g.empty:
            continue
        nid = f"cpcb-{sid}"
        st.stations[nid] = StationMeta(nid, m["name"], m["lat"], m["lng"], geodata.nearest_ward(m["lat"], m["lng"])[0],
                                       "reference", "cpcb", False)
        for pol in POLS:
            if pol not in g:
                continue
            for h, v in g[["hour", pol]].dropna().itertuples(index=False):
                st.add_reading(s.Reading(station_id=nid, pollutant=pol, value=float(v), unit=UNIT.get(pol, "ug/m3"),
                                         provenance=pv.make("observed", "cpcb", "station", observed_at=h.to_pydatetime(),
                                                            averaging_period="1h", quality_score=0.9)))
        k = int(g["point"].iloc[0])
        cell = Cell(f"era5-{k}", *POINTS[k])
        for row in g[["hour", "w_temp", "w_rh", "w_ws", "w_wd", "w_blh", "w_precip"]].dropna(subset=["w_temp"]).itertuples(index=False):
            st.add_weather(cell, row.hour.to_pydatetime(), s.Weather(
                temp_c=row.w_temp, rh=row.w_rh, wind_speed_ms=row.w_ws, wind_dir_deg=row.w_wd % 360,
                blh_m=None if pd.isna(row.w_blh) else row.w_blh, precip_mm=row.w_precip,
                provenance=pv.make("modelled", "era5", "grid-25km", observed_at=row.hour.to_pydatetime())))
    for k, (la, lo) in enumerate(POINTS):
        cell = Cell(f"cams-{k}", la, lo)
        c = cams[(cams["point"] == k) & (cams["hour"] >= t0) & (cams["hour"] <= t1)]
        for h, v25, v10 in c[["hour", "cams_pm25", "cams_pm10"]].itertuples(index=False):
            for var, v in (("pm25", v25), ("pm10", v10)):
                if not pd.isna(v):
                    st.add_cams(cell, var, h.to_pydatetime(), GridValue(float(v), "ug/m3", pv.make("modelled", "cams", "grid-0.4deg",
                                                                                               observed_at=h.to_pydatetime())))
    return st


def inject(st: Store, sid: str, pol: str, start: datetime, hours: int, factor: float) -> None:
    ts = st.readings.get((sid, pol))
    if ts is None:
        return
    for k in range(hours):
        t = start + timedelta(hours=k)
        hit = ts.at_or_before(t, timedelta(0))
        if hit:
            r = hit[1]
            shape = np.sin(np.pi * (k + 0.5) / hours)
            st.add_reading(r.model_copy(update={"value": round(r.value * (1 + (factor - 1) * shape), 1)}))


def set_values(st, sid, pol, start, hours, fn):
    ts = st.readings.get((sid, pol))
    for k in range(hours):
        t = start + timedelta(hours=k)
        hit = ts.at_or_before(t, timedelta(0)) if ts else None
        if hit:
            st.add_reading(hit[1].model_copy(update={"value": fn(k, hit[1].value)}))


def scan(st: Store, start: datetime, hours: int) -> list[s.PollutionEvent]:
    out = []
    for k in range(hours):
        t = start + timedelta(hours=k)
        health.check_all(st, t)
        out += anomaly.detect(st, t, emit=False).events
    return out


def evaluate_anomaly(panel, stations, cams, n_windows=30, seed=7):
    """Labelled cases only for precision/recall: injected spikes (positives) vs injected sensor faults (negatives).
    Real, unlabelled history is reported separately as an alarm rate (some of those are genuine local events)."""
    rng = random.Random(seed)
    by_station = {sid: g.sort_values("hour") for sid, g in panel[panel["hour"].dt.year == 2025].groupby("station_id") if sid in stations}
    tp = fn = fault_events = 0
    real_events = station_days = windows = 0
    fault_fp = {"flatline": 0, "pm25_gt_pm10": 0, "co_glitch": 0}
    for w in range(n_windows):
        start = datetime(2025, 1, 10, tzinfo=timezone.utc) + timedelta(hours=rng.randrange(0, 330 * 24))
        t0, t1 = pd.Timestamp(start - timedelta(hours=72)), pd.Timestamp(start + timedelta(hours=24))
        clean = build_store(by_station, stations, cams, t0, t1)
        refs = [sid for sid in clean.stations if len(clean.series(sid, "pm25", 24, start)) >= 18]
        if len(refs) < 3:
            continue
        windows += 1
        station_days += len(clean.stations)
        clean_events = scan(clean, start, 24)
        real_events += len(clean_events)
        clean_by_station = {sid for e in clean_events for sid in e.station_ids}
        target = rng.choice(refs)
        m = clean.stations[target]
        neighbour = min((x for x in refs if x != target), key=lambda x: haversine_km(m.lat, m.lng, clean.stations[x].lat, clean.stations[x].lng))
        spike_at, dur, fac = start + timedelta(hours=rng.randrange(4, 16)), rng.randrange(3, 7), rng.uniform(3, 6)
        st = build_store(by_station, stations, cams, t0, t1)
        for pol in ("pm25", "pm10"):
            inject(st, target, pol, spike_at, dur, fac)
            inject(st, neighbour, pol, spike_at, dur, 1 + (fac - 1) * 0.5)
        scan(st, start, 24)
        open_ = st.derived.get("open_events", {})
        hit = any(({target, neighbour} & set(e.station_ids)) and
                  open_.get(e.id, datetime.fromisoformat(e.detected_at.replace("Z", "+00:00"))) >= spike_at and
                  datetime.fromisoformat(e.detected_at.replace("Z", "+00:00")) < spike_at + timedelta(hours=dur)
                  for e in st.events)
        tp, fn = tp + hit, fn + (not hit)
        for fault in fault_fp:
            st = build_store(by_station, stations, cams, t0, t1)
            at = start + timedelta(hours=8)
            if fault == "flatline":
                set_values(st, target, "pm25", at - timedelta(hours=8), 8, lambda k, v: 30.0)
                set_values(st, target, "pm25", at, 3, lambda k, v: 300.0)
            elif fault == "pm25_gt_pm10":
                set_values(st, target, "pm25", at, 2, lambda k, v: 400.0)
                set_values(st, target, "pm10", at, 2, lambda k, v: 150.0)
            else:
                set_values(st, target, "co", at, 2, lambda k, v: v * 8)
            scan(st, start, 24)
            open_ = st.derived.get("open_events", {})
            # a false alarm = an event the fault caused: involves the target, active during the fault hours, and the
            # target was not already part of a real event in the clean run
            caused = [e for e in st.events if target in e.station_ids and target not in clean_by_station
                      and open_.get(e.id, datetime.fromisoformat(e.detected_at.replace("Z", "+00:00"))) >= at
                      and datetime.fromisoformat(e.detected_at.replace("Z", "+00:00")) < at + timedelta(hours=3)]
            fault_fp[fault] += len(caused)
            fault_events += len(caused)
        print(f"  window {w + 1}: {start:%Y-%m-%d %H}h  hit={hit}  tp={tp} fn={fn} fault_events={fault_events} real_events={real_events}")
    return {"precision": tp / (tp + fault_events) if tp + fault_events else 0.0, "recall": tp / (tp + fn) if tp + fn else 0.0,
            "real_events_per_station_day": real_events / max(station_days, 1), "tp": tp, "fn": fn,
            "fault_events": fault_events, "fault_false_alarms": fault_fp, "windows": windows}


def observed_exceedance(g: pd.DataFrame, t: pd.Timestamp) -> bool:
    w = g[(g["hour"] > t - pd.Timedelta(hours=24)) & (g["hour"] <= t + pd.Timedelta(hours=24))].set_index("hour")
    for pol, thr in (("pm25", 90), ("pm10", 250)):
        if pol in w:
            m = w[pol].rolling("24h", min_periods=16).mean()
            m = m[m.index > t]
            if (m > thr).any():
                return True
    return False


def evaluate_episodes(panel, stations, cams, every_days=4):
    by_station = {sid: g.sort_values("hour") for sid, g in panel.groupby("station_id") if sid in stations}
    probs, obs = [], []
    day = datetime(2024, 7, 1, 6, tzinfo=timezone.utc)
    end = datetime(2025, 12, 28, tzinfo=timezone.utc)
    n = 0
    while day < end:
        st = build_store(by_station, stations, cams, pd.Timestamp(day - timedelta(hours=72)), pd.Timestamp(day + timedelta(hours=73)))
        # only the issue-time past is visible to the forecast: drop readings after `day` (weather/CAMS stay: valid-time inputs)
        for ts in st.readings.values():
            keep = ts.window(None, day)
            ts._t, ts._v = [t for t, _ in keep], [v for _, v in keep]
        for sid in list(st.stations):
            fc = forecast.forecast(st, "station", sid, "naqi", day)
            if fc is None or fc.model_version.endswith("cams-fallback"):
                continue
            ep = forecast_interim.episode(st, geodata.nearest_ward(st.stations[sid].lat, st.stations[sid].lng)[0], day, fc)
            if ep is None:
                continue
            probs.append(ep.probability)
            obs.append(observed_exceedance(by_station[sid.removeprefix("cpcb-")], pd.Timestamp(day)))
        n += 1
        if n % 20 == 0:
            print(f"  episodes: {day:%Y-%m-%d}, {len(probs)} forecasts, {sum(obs)} observed exceedances")
        day += timedelta(days=every_days)
    p, o = np.array(probs), np.array(obs, bool)
    pred = p >= 0.5
    tp, fp, fn = int((pred & o).sum()), int((pred & ~o).sum()), int((~pred & o).sum())
    return {"precision": tp / (tp + fp) if tp + fp else 0.0, "recall": tp / (tp + fn) if tp + fn else 0.0,
            "brier": float(np.mean((p - o) ** 2)), "base_rate": float(o.mean()), "n": len(p), "tp": tp, "fp": fp, "fn": fn}


def main() -> None:
    t0 = time.time()
    panel, stations = load()
    cams = pd.read_parquet(HIST / "cams_points.parquet")
    print("anomaly engine ...")
    a = evaluate_anomaly(panel, stations, cams)
    print(a)
    print("episode forecast ...")
    e = evaluate_episodes(panel, stations, cams)
    print(e)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    split_a = f"{a['windows']} windows from 2025 CPCB history with injected spikes and sensor faults"
    split_e = f"test 2024-07..2025-12, every 4th day 06:30 UTC, {e['n']} station forecasts, base rate {e['base_rate']:.3f}"
    rows = [{"model": "anomaly", "version": VERSION_A, "metric": k, "value": round(a[k], 3), "split": split_a, "computed_at": now}
            for k in ("precision", "recall", "real_events_per_station_day")]
    rows += [{"model": "episode", "version": VERSION_E, "metric": k, "horizon_h": 24, "value": round(e[k], 3), "split": split_e,
              "computed_at": now} for k in ("precision", "recall", "brier")]
    OUT.write_text(json.dumps({"generated_at": now, "anomaly": a, "episode": e, "metrics": rows}, indent=1) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"wrote {OUT} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
