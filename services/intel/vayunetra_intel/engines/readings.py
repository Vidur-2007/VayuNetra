"""Deterministic statistics over Reading[] (no LLM): per-station series, rises over baseline, PM ratio, health."""
from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import datetime

from ..ports import parse_dt
from ..schemas import Reading

RISE = 1.5          # latest ≥ 1.5 × baseline median = "rose"


def series_by_station(readings: list[Reading]) -> dict[str, dict[str, list[tuple[datetime, float]]]]:
    out: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for r in readings:
        t = r.provenance.observed_at or r.provenance.generated_at
        out[r.station_id][r.pollutant].append((parse_dt(t), float(r.value)))
    for st in out.values():
        for p in st:
            st[p].sort(key=lambda x: x[0])
    return out


def _baseline(vals: list[float]) -> float | None:
    """Median of the earlier two-thirds of the window (the event hours are excluded)."""
    if len(vals) < 3:
        return None
    early = vals[: max(2, (len(vals) * 2) // 3)]
    return statistics.median(early)


def station_stats(points: list[tuple[datetime, float]]) -> dict:
    vals = [v for _, v in points]
    base = _baseline(vals)
    latest = vals[-1] if vals else None
    peak = max(vals) if vals else None
    return {"n": len(vals), "latest": latest, "peak": peak, "baseline": base,
            "rise": round(latest / base, 2) if base and latest is not None and base > 0 else None,
            "latest_at": points[-1][0].isoformat().replace("+00:00", "Z") if points else None}


def pollutant_summary(readings: list[Reading]) -> dict[str, dict]:
    """Across stations: mean latest, mean baseline, rise, max peak, number of stations that rose."""
    by = series_by_station(readings)
    agg: dict[str, dict] = {}
    pollutants = {p for st in by.values() for p in st}
    for p in sorted(pollutants):
        stats = [station_stats(st[p]) for st in by.values() if p in st]
        latest = [s["latest"] for s in stats if s["latest"] is not None]
        base = [s["baseline"] for s in stats if s["baseline"]]
        rose = [s for s in stats if s["rise"] and s["rise"] >= RISE]
        mean_latest = sum(latest) / len(latest) if latest else None
        mean_base = sum(base) / len(base) if base else None
        agg[p] = {"stations": len(stats), "latest": _r(mean_latest), "baseline": _r(mean_base),
                  "rise": round(mean_latest / mean_base, 2) if mean_latest and mean_base else None,
                  "peak": _r(max((s["peak"] for s in stats if s["peak"] is not None), default=None)),
                  "stations_rose": len(rose), "unit": next((r.unit for r in readings if r.pollutant == p), None)}
    return agg


def pm_ratio(readings: list[Reading]) -> float | None:
    """PM2.5/PM10 at the latest common hour, averaged over stations with both."""
    by = series_by_station(readings)
    ratios = []
    for st in by.values():
        if "pm25" in st and "pm10" in st and st["pm10"][-1][1] > 0:
            ratios.append(st["pm25"][-1][1] / st["pm10"][-1][1])
    return round(sum(ratios) / len(ratios), 2) if ratios else None


def onset(points: list[tuple[datetime, float]]) -> datetime | None:
    """First hour of the current excursion above RISE × baseline."""
    vals = [v for _, v in points]
    base = _baseline(vals)
    if not base:
        return None
    start = None
    for t, v in points:
        if v >= RISE * base:
            start = start or t
        else:
            start = None
    return start


def health(points: list[tuple[datetime, float]], clock: datetime, pollutant: str = "pm25") -> tuple[str, list[str]]:
    """ok | stale | flatline | offline (+ reasons). Drift needs a co-located reference and is checked by A."""
    if not points:
        return "offline", ["no readings in the window"]
    reasons = []
    age_h = (clock - points[-1][0]).total_seconds() / 3600
    if age_h > 3:
        return "stale", [f"last reading {age_h:.0f} h before the event"]
    last = [v for _, v in points[-6:]]
    if len(last) >= 6 and statistics.pstdev(last) < 0.05:
        return "flatline", [f"{pollutant} constant at {last[-1]} for {len(last)} h"]
    if any(v < 0 or (pollutant in ("pm25", "pm10") and v > 1500) for _, v in points):
        reasons.append("value outside the physical range")
        return "offline", reasons
    return "ok", reasons


def _r(x):
    return round(x, 2) if isinstance(x, float) else x
