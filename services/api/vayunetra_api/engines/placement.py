"""A22 (stretch): where to add the next k sensors — greedy maximum coverage on the 1 km grid.

A cell counts as covered when a healthy reference or low-cost/simulated station is within 3 km. Each step picks
the cell whose 3 km disc covers the most still-uncovered population (population_est: the labelled equal-share ward
estimate x cell area), then marks that disc covered. Additive endpoint: GET /api/air/placement?k=.
"""
from __future__ import annotations

import numpy as np

from .. import geodata
from ..store import Store
from . import hotspots

COVER_KM = 3.0
CELL_KM2 = 1.11 * 1.06   # 0.01 deg at Hyderabad's latitude


def suggest(st: Store, k: int = 5) -> list[dict]:
    c = hotspots.cells()
    pop = np.array([geodata.ward(w).density_est * CELL_KM2 for w in c.ward])
    with st.lock:
        sts = [m for m in st.stations.values() if m.kind != "grid" and m.health == "ok"]
    covered = np.zeros(len(c.lat), bool)
    if sts:
        d = hotspots._dist(c.lat, c.lng, np.array([m.lat for m in sts]), np.array([m.lng for m in sts]))
        covered = d.min(axis=1) <= COVER_KM
    disc = hotspots._dist(c.lat, c.lng, c.lat, c.lng) <= COVER_KM          # cells x cells
    out = []
    for _ in range(k):
        gain = (disc & ~covered[None, :]) @ pop
        i = int(gain.argmax())
        if gain[i] <= 0:
            break
        out.append({"lat": float(c.lat[i]), "lng": float(c.lng[i]), "ward_id": c.ward[i], "ward_name": geodata.ward(c.ward[i]).name,
                    "covered_population_est": int(round(gain[i])),
                    "reason": f"covers ~{gain[i]:,.0f} people (equal-share estimate) with no healthy station within {COVER_KM:.0f} km"})
        covered |= disc[i]
    return out
