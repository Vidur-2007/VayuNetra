"""Indian National Air Quality Index (CPCB, 2014), master spec §11. Never US/EU AQI.

Sub-index: I = (I_hi - I_lo) / (B_hi - B_lo) * (C - B_lo) + I_lo, using the CPCB breakpoint table (integer band
edges as published: e.g. PM2.5 61-90 -> 101-200). NAQI = max sub-index; `sufficient` needs >= 3 pollutants
including PM2.5 or PM10. Concentrations: PM10, PM2.5, NO2, SO2, NH3 = 24 h mean (>= 16 valid hours, as CPCB
requires); CO, O3 = maximum 8 h running mean (each 8 h window needs >= 6 valid hours). CO in mg/m3, others ug/m3.
Fractional concentrations between two published integer edges are bridged linearly.
CPCB leaves the Severe band open-ended; the upper concentrations marked * are an assumption so the index caps at 500.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

# (B_lo, B_hi, I_lo, I_hi) per band, CPCB NAQI breakpoints
_BANDS: dict[str, list[tuple[float, float, int, int]]] = {
    "pm10": [(0, 50, 0, 50), (51, 100, 51, 100), (101, 250, 101, 200), (251, 350, 201, 300), (351, 430, 301, 400), (431, 510, 401, 500)],
    "pm25": [(0, 30, 0, 50), (31, 60, 51, 100), (61, 90, 101, 200), (91, 120, 201, 300), (121, 250, 301, 400), (251, 380, 401, 500)],
    "no2":  [(0, 40, 0, 50), (41, 80, 51, 100), (81, 180, 101, 200), (181, 280, 201, 300), (281, 400, 301, 400), (401, 520, 401, 500)],
    "o3":   [(0, 50, 0, 50), (51, 100, 51, 100), (101, 168, 101, 200), (169, 208, 201, 300), (209, 748, 301, 400), (749, 1000, 401, 500)],
    "co":   [(0, 1.0, 0, 50), (1.1, 2.0, 51, 100), (2.1, 10, 101, 200), (10.1, 17, 201, 300), (17.1, 34, 301, 400), (34.1, 51, 401, 500)],
    "so2":  [(0, 40, 0, 50), (41, 80, 51, 100), (81, 380, 101, 200), (381, 800, 201, 300), (801, 1600, 301, 400), (1601, 2400, 401, 500)],
    "nh3":  [(0, 200, 0, 50), (201, 400, 51, 100), (401, 800, 101, 200), (801, 1200, 201, 300), (1201, 1800, 301, 400), (1801, 2600, 401, 500)],
}

AVERAGING = {"pm10": "24h", "pm25": "24h", "no2": "24h", "so2": "24h", "nh3": "24h", "co": "8h", "o3": "8h"}
UNITS = {p: ("mg/m3" if p == "co" else "ug/m3") for p in _BANDS}
MIN_HOURS_24H = 16
MIN_HOURS_8H = 6

# Band edges shared with the frontends' band helper (master §11, §12.5)
BAND_EDGES: list[tuple[int, str]] = [(50, "good"), (100, "satisfactory"), (200, "moderate"),
                                     (300, "poor"), (400, "very_poor"), (500, "severe")]


def round_half_up(x: float) -> int:
    return int(math.floor(x + 0.5))


def sub_index(pollutant: str, conc: float) -> float:
    """CPCB sub-index for one pollutant at an already-averaged concentration. Capped at 500."""
    if pollutant not in _BANDS:
        raise ValueError(f"unknown pollutant {pollutant!r}")
    if conc < 0:
        raise ValueError("concentration must be >= 0")
    prev: tuple[float, int] | None = None  # (B_hi, I_hi) of the band below
    for b_lo, b_hi, i_lo, i_hi in _BANDS[pollutant]:
        if prev is not None and conc < b_lo:
            # fractional value in the gap between published integer edges (e.g. PM2.5 30-31): bridge linearly so
            # the index never dips; exact CPCB values at every integer concentration
            return prev[1] + (i_lo - prev[1]) * (conc - prev[0]) / (b_lo - prev[0])
        if conc <= b_hi:
            return max(0.0, (i_hi - i_lo) / (b_hi - b_lo) * (conc - b_lo) + i_lo)
        prev = (b_hi, i_hi)
    return 500.0


def band(value: float) -> str:
    for edge, name in BAND_EDGES:
        if value <= edge:
            return name
    return "severe"


@dataclass(frozen=True)
class NaqiResult:
    value: int
    band: str
    dominant: str
    sufficient: bool
    sub_indices: dict[str, int]


def compute(concentrations: Mapping[str, float | None]) -> NaqiResult:
    """NAQI from averaged concentrations {pollutant: value}. Pollutants with None are ignored."""
    conc = {p: v for p, v in concentrations.items() if v is not None}
    if not conc:
        raise ValueError("no pollutant concentrations given")
    subs = {p: round_half_up(sub_index(p, v)) for p, v in conc.items()}
    dominant = max(subs, key=lambda p: subs[p])
    value = subs[dominant]
    sufficient = len(subs) >= 3 and ("pm25" in subs or "pm10" in subs)
    return NaqiResult(value=value, band=band(value), dominant=dominant, sufficient=sufficient, sub_indices=subs)


def averaged(pollutant: str, hourly: Mapping[datetime, float], at: datetime) -> tuple[float | None, int]:
    """CPCB averaging for one pollutant from hourly values keyed by hour start.
    Returns (concentration or None if incomplete, valid hours used)."""
    end = at.replace(minute=0, second=0, microsecond=0)
    hours = [end - timedelta(hours=k) for k in range(24)]
    if AVERAGING[pollutant] == "24h":
        vals = [hourly[h] for h in hours if h in hourly]
        return (sum(vals) / len(vals) if len(vals) >= MIN_HOURS_24H else None), len(vals)
    best, used = None, 0
    for e in range(17):  # 8 h windows ending inside the last 24 h
        win = [hourly[end - timedelta(hours=e + k)] for k in range(8) if end - timedelta(hours=e + k) in hourly]
        if len(win) >= MIN_HOURS_8H:
            m = sum(win) / len(win)
            if best is None or m > best:
                best, used = m, len(win)
    return best, used
