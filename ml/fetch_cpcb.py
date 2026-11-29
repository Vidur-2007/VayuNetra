"""A11 (part 1): Hyderabad CPCB/TSPCB station history -> data/history/cpcb_hyderabad_<year>.parquet (hourly).

Source: Vonter/india-cpcb-aqi yearly releases (15-minute CPCB data, ODbL 1.0; underlying data CPCB), public, no key.
Each yearly parquet is ~0.3-0.7 GB, sorted by state with min/max statistics per row group, so only row groups
that can contain Telangana are read over HTTP range requests. 15-minute values are averaged to hourly means,
labelled by the hour they start (UTC; source timestamps are IST, see fetch_year), with the number of valid 15-minute values kept for completeness.

Usage (from repo root):  services/api/.venv/Scripts/python ml/fetch_cpcb.py 2019 2020 ... 2025
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import fsspec
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "history"
URL = "https://github.com/Vonter/india-cpcb-aqi/releases/download/{y}/cpcb-air-quality-{y}.parquet"
STATE, CITY = "Telangana", "Hyderabad"
IST_OFFSET = pd.Timedelta(hours=5, minutes=30)

# source column (encoding of the unit sign differs by year) -> contract pollutant
POLLUTANT_PREFIX = {"PM2.5": "pm25", "PM10": "pm10", "NO2": "no2", "SO2": "so2", "CO": "co", "Ozone": "o3", "NH3": "nh3"}
WEATHER_PREFIX = {"AT": "temp_c", "RH": "rh", "WS": "ws_ms", "WD": "wd_deg", "BP": "bp_mmhg"}
RANGE = {"pm25": (0, 1000), "pm10": (0, 2000), "no2": (0, 1000), "so2": (0, 1000), "co": (0, 50), "o3": (0, 1000), "nh3": (0, 2000)}


def _stat(rg, name):
    for i in range(rg.num_columns):
        c = rg.column(i)
        if c.path_in_schema == name and c.statistics is not None and c.statistics.has_min_max:
            return c.statistics.min, c.statistics.max
    return None


def _columns(schema: pa.Schema) -> dict[str, str]:
    out = {}
    for name in schema.names:
        head = name.split(" (")[0]
        if head in POLLUTANT_PREFIX:
            out[name] = POLLUTANT_PREFIX[head]
        elif head in WEATHER_PREFIX:
            out[name] = WEATHER_PREFIX[head]
    return out


def fetch_year(year: int) -> Path | None:
    t0 = time.time()
    fs = fsspec.filesystem("https")
    with fs.open(URL.format(y=year), block_size=4 * 2**20) as f:
        pf = pq.ParquetFile(f)
        md = pf.metadata
        groups = [g for g in range(md.num_row_groups)
                  if (st := _stat(md.row_group(g), "State")) is None or st[0] <= STATE <= st[1]]
        cols = _columns(pf.schema_arrow)
        need = ["Station ID", "State", "City", "Station Name", "Timestamp"] + list(cols)
        tables = [pf.read_row_group(g, columns=need) for g in groups]
    if not tables:
        print(f"{year}: no Telangana row groups")
        return None
    df = pa.concat_tables(tables).to_pandas()
    df = df[(df["State"] == STATE) & (df["City"] == CITY)].rename(columns=cols)
    if df.empty:
        print(f"{year}: no Hyderabad rows")
        return None
    for pol, (lo, hi) in RANGE.items():
        if pol in df:
            df.loc[(df[pol] < lo) | (df[pol] > hi), pol] = float("nan")
    # The source labels timestamps UTC, but they are IST wall-clock times: ozone peaks at 13:00, temperature at 14:00
    # and NO2 at the 10:00 rush hour in those labels. Shift each 15-min sample to true UTC before averaging.
    ts = pd.to_datetime(df["Timestamp"]).dt.tz_localize(None) - IST_OFFSET
    df["hour"] = (ts - pd.Timedelta(seconds=1)).dt.floor("h").dt.tz_localize("UTC")   # period ends -> hour start
    value_cols = [c for c in set(cols.values()) if c in df]
    g = df.groupby(["Station ID", "Station Name", "hour"])
    hourly = g[value_cols].mean()
    counts = g[[c for c in value_cols if c in POLLUTANT_PREFIX.values()]].count().add_prefix("n_")
    out = hourly.join(counts).reset_index().rename(columns={"Station ID": "station_id", "Station Name": "station_name"})
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"cpcb_hyderabad_{year}.parquet"
    out.to_parquet(path, index=False)
    print(f"{year}: {len(groups)}/{md.num_row_groups} row groups read, {out['station_id'].nunique()} stations, "
          f"{len(out):,} station-hours, {path.stat().st_size / 1024:.0f} KB, {time.time() - t0:.0f}s")
    return path


if __name__ == "__main__":
    for y in [int(a) for a in sys.argv[1:]] or range(2019, 2026):
        fetch_year(y)
