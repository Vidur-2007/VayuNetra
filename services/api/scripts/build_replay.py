"""A6: build replay datasets data/replay/<episode_id>.json.gz from real history (plus one labelled synthetic episode).

Each dataset covers 72 h before the episode start (baseline for NAQI, anomalies and simulated sensors) to its end
(weather and CAMS to 72 h after it, so the forecast has a horizon at every step):
  weather   Open-Meteo archive (ERA5), 30-cell 0.1 deg grid                      no key
  cams      Open-Meteo air-quality history (CAMS global), 3x3 grid               no key
  stations  OpenAQ S3 archive (openaq-data-archive, public), Hyderabad stations   no key for the files; the station
            list comes from data/replay/openaq_locations.json, created once with OPENAQ_API_KEY (--discover)
History episodes (diwali_2025, bhogi_2026) are NOT built without ground-station data: CAMS has no fireworks or
bonfire emissions, so a CAMS-only "Diwali" would show no spike and misrepresent the episode.
construction_synthetic = real archived weather + CAMS, plus two clearly labelled synthetic low-cost sensors in one
ward with a coarse-dust spike (is_simulated=true).

Usage (from services/api):
  .venv/Scripts/python scripts/build_replay.py --discover            # needs OPENAQ_API_KEY, writes the station list
  .venv/Scripts/python scripts/build_replay.py diwali_2025 bhogi_2026 construction_synthetic
"""
from __future__ import annotations

import csv
import gzip
import io
import json
import math
import random
import sys
import tempfile
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vayunetra_api import geodata, replay  # noqa: E402
from vayunetra_api.core import clock  # noqa: E402
from vayunetra_api.core.config import REPLAY_DIR, get_settings  # noqa: E402
from vayunetra_api.ingest import openmeteo  # noqa: E402
from vayunetra_api.ingest.units import to_contract  # noqa: E402

ARCHIVE_WEATHER = "https://archive-api.open-meteo.com/v1/archive"
S3 = "https://openaq-data-archive.s3.amazonaws.com/records/csv.gz"
LOCATIONS_FILE = REPLAY_DIR / "openaq_locations.json"
PRE_H = 72
POST_H = 72   # weather + CAMS beyond the episode end, so forecasts work up to the last step
UA = {"User-Agent": "vayunetra-build-replay/0.1"}
POLLUTANTS = {"pm25", "pm10", "no2", "so2", "co", "o3", "nh3"}


def hour_iso(t: datetime) -> str:
    return clock.iso(t.replace(minute=0, second=0, microsecond=0))


def window(ep) -> tuple[datetime, datetime, datetime]:
    start, end = clock.parse(ep.start_at), clock.parse(ep.end_at)
    return start - timedelta(hours=PRE_H), start, end


# ------------------------------------------------------------------ Open-Meteo archive (weather + CAMS)

def fetch_weather(c: httpx.Client, t0: datetime, t1: datetime) -> dict:
    cells = openmeteo.grid_cells()
    r = c.get(ARCHIVE_WEATHER, params={
        "latitude": ",".join(str(x.lat) for x in cells), "longitude": ",".join(str(x.lng) for x in cells),
        "start_date": f"{t0:%Y-%m-%d}", "end_date": f"{t1:%Y-%m-%d}", "hourly": ",".join(openmeteo.WEATHER_VARS),
        "wind_speed_unit": "ms", "timezone": "GMT"})
    r.raise_for_status()
    out = {}
    for cell, loc in zip(cells, r.json() if isinstance(r.json(), list) else [r.json()]):
        h = loc["hourly"]
        rows = []
        for i, ts in enumerate(h["time"]):
            t = clock.parse(ts + ":00Z")
            if not t0 <= t <= t1:
                continue
            vals = [h.get(v, [None] * len(h["time"]))[i] for v in openmeteo.WEATHER_VARS]
            if None in vals[:4]:
                continue
            rows.append([hour_iso(t)] + vals)
        out[cell.id] = {"lat": cell.lat, "lng": cell.lng, "rows": rows}
    return out


def fetch_cams(c: httpx.Client, t0: datetime, t1: datetime) -> dict:
    cells = openmeteo.cams_cells()
    r = c.get(openmeteo.AQ_URL, params={
        "latitude": ",".join(str(x.lat) for x in cells), "longitude": ",".join(str(x.lng) for x in cells),
        "start_date": f"{t0:%Y-%m-%d}", "end_date": f"{t1:%Y-%m-%d}", "hourly": ",".join(openmeteo.AQ_VARS),
        "timezone": "GMT"})
    r.raise_for_status()
    out = {}
    for cell, loc in zip(cells, r.json() if isinstance(r.json(), list) else [r.json()]):
        h = loc["hourly"]
        vars_: dict[str, list] = {}
        for api_var, var in openmeteo.AQ_VARS.items():
            for ts, v in zip(h["time"], h.get(api_var) or []):
                t = clock.parse(ts + ":00Z")
                if v is None or not t0 <= t <= t1:
                    continue
                vars_.setdefault(var, []).append([hour_iso(t), round(v / 1000 if var == "co" else v, 4)])
        out[cell.id] = {"lat": cell.lat, "lng": cell.lng, "vars": vars_}
    return out


# ------------------------------------------------------------------ OpenAQ (discovery with key, history from S3)

def discover() -> None:
    key = get_settings().openaq_api_key
    if not key:
        sys.exit("OPENAQ_API_KEY is not set in services/api/.env")
    w, so, e, n = geodata.city_bbox()
    r = httpx.get("https://api.openaq.org/v3/locations", headers={**UA, "X-API-Key": key}, timeout=60,
                  params={"bbox": f"{w - 0.12:.4f},{so - 0.08:.4f},{e + 0.08:.4f},{n + 0.08:.4f}", "limit": 100})
    r.raise_for_status()
    locs = []
    for loc in r.json().get("results", []):
        pols = sorted({x["parameter"]["name"] for x in loc.get("sensors", [])} & POLLUTANTS)
        if not pols or not loc.get("coordinates"):
            continue
        locs.append({"id": loc["id"], "name": loc.get("name"), "lat": loc["coordinates"]["latitude"],
                     "lng": loc["coordinates"]["longitude"], "is_monitor": bool(loc.get("isMonitor")), "pollutants": pols,
                     "provider": (loc.get("provider") or {}).get("name"), "owner": (loc.get("owner") or {}).get("name")})
    LOCATIONS_FILE.write_text(json.dumps({"source": "OpenAQ v3 /locations (public metadata)", "fetched_at": clock.iso(clock.now()),
                                          "locations": locs}, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {len(locs)} locations -> {LOCATIONS_FILE}")


def s3_day(c: httpx.Client, loc_id: int, day: datetime, tmp: Path) -> list[dict]:
    url = f"{S3}/locationid={loc_id}/year={day:%Y}/month={day:%m}/location-{loc_id}-{day:%Y%m%d}.csv.gz"
    r = c.get(url)
    if r.status_code != 200:
        return []
    f = tmp / f"{loc_id}-{day:%Y%m%d}.csv.gz"
    f.write_bytes(r.content)
    return list(csv.DictReader(io.StringIO(gzip.decompress(f.read_bytes()).decode("utf-8"))))


def station_history(c: httpx.Client, t0: datetime, t1: datetime, tmp: Path) -> tuple[list[dict], dict]:
    if not LOCATIONS_FILE.exists():
        return [], {}
    locs = json.loads(LOCATIONS_FILE.read_text(encoding="utf-8"))["locations"]
    stations, readings = [], {}
    days = sorted({(t0 + timedelta(hours=h)).date() for h in range(int((t1 - t0).total_seconds() // 3600) + 25)})
    for loc in locs:
        acc: dict[tuple[str, str], list[float]] = defaultdict(list)
        for d in days:
            for row in s3_day(c, loc["id"], datetime(d.year, d.month, d.day, tzinfo=timezone.utc), tmp):
                pol = row.get("parameter")
                if pol not in POLLUTANTS:
                    continue
                try:
                    v = float(row["value"])
                    t = datetime.fromisoformat(row["datetime"]).astimezone(timezone.utc)
                    value, _, _ = to_contract(pol, v, row["units"])
                except (ValueError, KeyError):
                    continue
                if v < 0:
                    continue
                hour = (t - timedelta(seconds=1)).replace(minute=0, second=0, microsecond=0)  # period end -> hour start
                if t0 <= hour <= t1:
                    acc[(pol, hour_iso(hour))].append(value)
        if not acc:
            continue
        sid = f"openaq-{loc['id']}"
        stations.append({"id": sid, "name": loc["name"] or sid, "lat": loc["lat"], "lng": loc["lng"],
                         "kind": "reference" if loc["is_monitor"] else "lowcost", "provider": "openaq",
                         "is_simulated": False, "lineage": [f"openaq-s3:locationid={loc['id']}", loc.get("owner") or ""]})
        per: dict[str, list] = defaultdict(list)
        for (pol, h), vals in sorted(acc.items(), key=lambda x: x[0][1]):
            per[pol].append([h, round(sum(vals) / len(vals), 3 if pol == "co" else 1)])
        readings[sid] = dict(per)
        print(f"  {sid} {loc['name']}: {sum(len(v) for v in per.values())} hourly values")
    return stations, readings


# ------------------------------------------------------------------ CPCB station history (data/history, preferred)

HISTORY = REPLAY_DIR.parent / "history"


def local_history(t0: datetime, t1: datetime) -> tuple[list[dict], dict]:
    """Stations + hourly readings from data/history (ml/fetch_cpcb.py), if the years are there."""
    import pandas as pd
    files = [HISTORY / f"cpcb_hyderabad_{y}.parquet" for y in range(t0.year, t1.year + 1)]
    if not all(f.exists() for f in files):
        return [], {}
    meta = {s["id"]: s for s in json.loads((HISTORY / "stations.json").read_text(encoding="utf-8"))["stations"]}
    df = pd.concat([pd.read_parquet(f) for f in files])
    df = df[(df["hour"] >= pd.Timestamp(t0).floor("h")) & (df["hour"] <= pd.Timestamp(t1))]
    stations, readings = [], {}
    for site, g in df.groupby("station_id"):
        if site not in meta:
            continue
        per = {}
        for pol in sorted(POLLUTANTS):
            if pol not in g:
                continue
            s_ = g[["hour", pol]].dropna()
            if len(s_):
                per[pol] = [[hour_iso(h.to_pydatetime()), round(float(v), 3 if pol == "co" else 1)] for h, v in s_.itertuples(index=False)]
        if not per:
            continue
        m = meta[site]
        sid = f"cpcb-{site}"
        stations.append({"id": sid, "name": m["name"], "lat": m["lat"], "lng": m["lng"], "kind": "reference",
                         "provider": "cpcb", "is_simulated": False,
                         "lineage": [f"cpcb:{site}", "via Vonter/india-cpcb-aqi", "coordinates approximate"]})
        readings[sid] = per
        print(f"  {sid} {m['name']}: {sum(len(v) for v in per.values())} hourly values")
    return stations, readings


# ------------------------------------------------------------------ synthetic construction-dust spike

def construction_ward() -> str:
    counts = defaultdict(int)
    for f in geodata.features("construction").features:
        lng, lat = f.geometry.coordinates if f.geometry.type == "Point" else f.geometry.coordinates[0][0]
        wid = geodata.ward_for_point(lat, lng, snap_km=0)
        if wid:
            counts[wid] += 1
    return max(counts, key=counts.get)


def synthetic_construction(cams: dict, t0: datetime, start: datetime, end: datetime) -> tuple[list[dict], dict, str]:
    wid = construction_ward()
    w = geodata.ward(wid)
    rng = random.Random(20261110)
    cell = min(cams.values(), key=lambda c: (c["lat"] - w.lat) ** 2 + (c["lng"] - w.lng) ** 2)
    base = {pol: dict(cell["vars"].get(pol, [])) for pol in ("pm25", "pm10")}
    spike_start = start + timedelta(hours=3)          # 09:00 IST: site works begin
    stations, readings = [], {}
    for k, (dlat, dlng, share) in enumerate(((0.003, -0.002, 1.0), (-0.002, 0.003, 0.75)), start=1):
        sid = f"syn-con-{k}"
        stations.append({"id": sid, "name": f"Synthetic sensor {k} (construction scenario)", "lat": round(w.lat + dlat, 5),
                         "lng": round(w.lng + dlng, 5), "kind": "simulated", "provider": "sensor-sim", "is_simulated": True,
                         "lineage": ["synthetic: construction-dust scenario", "baseline: open-meteo-cams history"]})
        per = {}
        for pol in ("pm25", "pm10"):
            rows = []
            t = t0
            while t <= end:
                b = base[pol].get(hour_iso(t))
                if b is not None:
                    h = (t - spike_start).total_seconds() / 3600
                    bump = 0.0
                    if 0 <= h <= 8:                       # 8 h work-day plume, coarse dominated (PM2.5/PM10 ~ 0.2)
                        shape = math.sin(math.pi * h / 8) ** 0.7
                        bump = shape * (420 if pol == "pm10" else 80) * share
                    v = max(0.0, b * 1.1 * (1 + rng.gauss(0, 0.06)) + bump)
                    rows.append([hour_iso(t), round(v, 1)])
                t += timedelta(hours=1)
            per[pol] = rows
        readings[sid] = per
    return stations, readings, wid


# ------------------------------------------------------------------ main

def build(episode_id: str) -> Path | None:
    ep = replay.get_episode(episode_id)
    t0, start, end = window(ep)
    tmp = Path(tempfile.mkdtemp(prefix=f"vn-replay-{episode_id}-"))
    print(f"{episode_id}: {clock.iso(t0)} .. {clock.iso(end)}  (downloads -> {tmp})")
    with httpx.Client(timeout=120, headers=UA, follow_redirects=True) as c:
        horizon = end + timedelta(hours=POST_H)   # archived hours after the clock play the forecast (labelled replay)
        weather = fetch_weather(c, t0, horizon)
        cams = fetch_cams(c, t0, horizon)
        sources = [{"provider": "open-meteo-weather", "detail": "Open-Meteo archive (ERA5)", "licence": "CC BY 4.0"},
                   {"provider": "open-meteo-cams", "detail": "Open-Meteo air quality history (CAMS global)", "licence": "CC BY 4.0"}]
        note = ""
        if ep.kind == "synthetic":
            stations, readings, wid = synthetic_construction(cams, t0, start, end)
            sources.append({"provider": "sensor-sim", "detail": f"synthetic construction-dust spike in ward {wid}",
                            "licence": "VayuNetra simulated data"})
            note = f"Synthetic coarse-dust spike in ward {wid} from {clock.iso(start + timedelta(hours=3))}, 8 h."
        else:
            stations, readings = local_history(t0, end)
            if not stations:
                stations, readings = station_history(c, t0, end, tmp)
            if not stations:
                print(f"  NOT BUILT: no ground-station history. Run --discover with OPENAQ_API_KEY first "
                      f"({LOCATIONS_FILE.name} missing or empty). CAMS alone has no {episode_id} signal.")
                return None
            if stations[0]["provider"] == "cpcb":
                sources.append({"provider": "cpcb", "detail": "CPCB/TSPCB CAAQMS via Vonter/india-cpcb-aqi (data/history)",
                                "licence": "ODbL 1.0; data CPCB"})
            else:
                sources.append({"provider": "openaq", "detail": "OpenAQ S3 archive (station owners: CPCB/TSPCB)",
                                "licence": "CC BY 4.0"})
    doc = {"episode_id": episode_id, "kind": ep.kind, "built_at": clock.iso(clock.now()), "note": note,
           "window": {"data_from": clock.iso(t0), "start_at": ep.start_at, "end_at": ep.end_at},
           "sources": sources, "weather_vars": openmeteo.WEATHER_VARS,
           "stations": stations, "readings": readings, "weather": weather, "cams": cams}
    out = REPLAY_DIR / f"{episode_id}.json.gz"
    out.write_bytes(gzip.compress(json.dumps(doc, separators=(",", ":")).encode("utf-8"), mtime=0))
    print(f"  wrote {out.name}: {len(stations)} stations, {len(weather)} weather cells, {len(cams)} CAMS cells, "
          f"{out.stat().st_size / 1024:.0f} KB")
    return out


def main() -> None:
    args = sys.argv[1:]
    if "--discover" in args:
        discover()
        args.remove("--discover")
    for ep in args or [e.id for e in replay.episodes()]:
        build(ep)


if __name__ == "__main__":
    main()
