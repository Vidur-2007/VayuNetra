"""A5: station health checks (every non-grid station), run after each pipeline pass.

  offline    no reading for > 6 h
  stale      no reading for > 2 h
  flatline   >= 6 identical hourly PM values (max - min < 0.05) in the last 6 h (a flat gas channel, common for
             CO reported to 2 decimals, is recorded as a reason only)
  drift      24 h median ratio to the neighbour truth (reference stations / CAMS) outside 0.6-1.6, or the ratio
             changed by > 40 % between the first and last 12 h; or >= 3 of the last 6 h out of physical range
  ok         otherwise
Neighbour disagreement for 3 h is recorded as a reason but does not change health on its own (it may be a real
local event). Priority: offline > stale > flatline > drift > ok.
"""
from __future__ import annotations

import statistics
from datetime import datetime, timedelta

from ..core import clock
from ..store import Store, hour_floor
from . import simulator

RANGE = {"pm25": (0, 1000), "pm10": (0, 2000), "no2": (0, 2000), "so2": (0, 3000), "co": (0, 60), "o3": (0, 1500),
         "nh3": (0, 3000)}
STALE_H, OFFLINE_H = 2, 6


def check(st: Store, station_id: str, at: datetime) -> tuple[str, tuple[str, ...]]:
    at = hour_floor(at)
    last = st.last_reading_time(station_id, at)
    if last is None or at - last > timedelta(hours=OFFLINE_H):
        return "offline", ("no reading for > 6 h",)
    if at - last > timedelta(hours=STALE_H):
        return "stale", (f"last reading {int((at - last).total_seconds() // 3600)} h ago",)
    reasons: list[str] = []
    health = "ok"
    meta = st.stations[station_id]
    for pol in st.pollutants_of(station_id):
        recent = st.series(station_id, pol, 6, at)
        vals = [r.value for r in recent]
        if len(vals) >= 6 and max(vals) - min(vals) < 0.05:
            if pol in ("pm25", "pm10"):
                return "flatline", (f"{pol} unchanged for {len(vals)} h",)
            reasons.append(f"{pol} unchanged for {len(vals)} h (gas channel; PM health unaffected)")
        lo, hi = RANGE.get(pol, (0, float("inf")))
        if sum(1 for v in vals if not lo <= v <= hi) >= 3:
            health, reasons = "drift", reasons + [f"{pol} out of physical range"]
    if meta.kind in ("simulated", "lowcost"):
        for pol in ("pm25", "pm10"):
            h, why = _vs_neighbours(st, station_id, pol, at)
            if h == "drift":
                health = "drift"
            reasons += why
    return health, tuple(reasons)


def _vs_neighbours(st: Store, station_id: str, pol: str, at: datetime) -> tuple[str, list[str]]:
    m = st.stations[station_id]
    rows = st.series(station_id, pol, 24, at)
    ratios = []
    for r in rows:
        t = simulator.truth(st, m.lat, m.lng, pol, _t(r))
        if t and t[0] > 1:
            ratios.append(r.value / t[0])
    if len(ratios) < 12:
        return "ok", []
    why = []
    med = statistics.median(ratios)
    first, last = statistics.median(ratios[:12]), statistics.median(ratios[-12:])
    if not 0.6 <= med <= 1.6:
        why.append(f"{pol} reads {med:.2f}x its neighbours (24 h median)")
    if first > 0 and abs(last / first - 1) > 0.4:
        why.append(f"{pol} ratio to neighbours changed {last / first - 1:+.0%} in 24 h")
    if why:
        return "drift", why
    if all(abs(x - 1) > 0.6 for x in ratios[-3:]):
        return "ok", [f"{pol} disagrees with neighbours for 3 h"]
    return "ok", []


def _t(r):
    return clock.parse(r.provenance.observed_at)


def check_all(st: Store, at: datetime) -> dict[str, str]:
    with st.lock:
        ids = [sid for sid, m in st.stations.items() if m.kind != "grid"]
    out = {}
    for sid in ids:
        h, why = check(st, sid, at)
        st.set_health(sid, h, why)
        out[sid] = h
    return out
