"""Indian National Air Quality Index (CPCB), master spec §11.

Sub-index per pollutant by linear interpolation inside the CPCB breakpoint band; NAQI = max sub-index;
sufficient only with >= 3 pollutants including PM2.5 or PM10. Averaging the caller must apply before calling:
PM10, PM2.5, NO2, SO2, NH3 = 24 h mean; CO, O3 = max 8 h mean. CO in mg/m3, the rest in ug/m3.

Bands are treated as continuous (each band starts where the previous one ends), which matches the CPCB
calculator on integer concentrations to within rounding. The CPCB table leaves the Severe band open-ended;
the upper concentrations used here (marked *) are an assumption so the index tops out at 500.
"""
from __future__ import annotations

from dataclasses import dataclass

# (concentration upper bound, index upper bound) per band, starting from (0, 0)
_BANDS: dict[str, list[tuple[float, float]]] = {
    #        Good       Satisfactory  Moderate     Poor          Very poor     Severe*
    "pm10": [(50, 50), (100, 100), (250, 200), (350, 300), (430, 400), (510, 500)],
    "pm25": [(30, 50), (60, 100), (90, 200), (120, 300), (250, 400), (380, 500)],
    "no2":  [(40, 50), (80, 100), (180, 200), (280, 300), (400, 400), (520, 500)],
    "o3":   [(50, 50), (100, 100), (168, 200), (208, 300), (748, 400), (1000, 500)],
    "co":   [(1.0, 50), (2.0, 100), (10, 200), (17, 300), (34, 400), (51, 500)],
    "so2":  [(40, 50), (80, 100), (380, 200), (800, 300), (1600, 400), (2400, 500)],
    "nh3":  [(200, 50), (400, 100), (800, 200), (1200, 300), (1800, 400), (2600, 500)],
}

AVERAGING = {"pm10": "24h", "pm25": "24h", "no2": "24h", "so2": "24h", "nh3": "24h", "co": "8h", "o3": "8h"}
UNITS = {p: ("mg/m3" if p == "co" else "ug/m3") for p in _BANDS}

# Band edges shared with the frontends' band helper (master §11, §12.5)
BAND_EDGES: list[tuple[int, str]] = [(50, "good"), (100, "satisfactory"), (200, "moderate"),
                                     (300, "poor"), (400, "very_poor"), (500, "severe")]


def sub_index(pollutant: str, conc: float) -> float:
    """CPCB sub-index for one pollutant at an already-averaged concentration. Capped at 500."""
    if pollutant not in _BANDS:
        raise ValueError(f"unknown pollutant {pollutant!r}")
    if conc < 0:
        raise ValueError("concentration must be >= 0")
    lo_c, lo_i = 0.0, 0.0
    for hi_c, hi_i in _BANDS[pollutant]:
        if conc <= hi_c:
            return lo_i + (hi_i - lo_i) * (conc - lo_c) / (hi_c - lo_c)
        lo_c, lo_i = hi_c, hi_i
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


def compute(concentrations: dict[str, float]) -> NaqiResult:
    """NAQI from averaged concentrations {pollutant: value}. Pollutants with None are ignored."""
    conc = {p: v for p, v in concentrations.items() if v is not None}
    if not conc:
        raise ValueError("no pollutant concentrations given")
    subs = {p: round(sub_index(p, v)) for p, v in conc.items()}
    dominant = max(subs, key=lambda p: subs[p])
    value = subs[dominant]
    sufficient = len(subs) >= 3 and ("pm25" in subs or "pm10" in subs)
    return NaqiResult(value=value, band=band(value), dominant=dominant, sufficient=sufficient, sub_indices=subs)
