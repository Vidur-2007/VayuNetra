"""A4: CPCB NAQI engine (master §11) — breakpoints, worked examples, averaging rules, sufficiency."""
from datetime import datetime, timedelta, timezone

import pytest

from vayunetra_api.engines import naqi

# CPCB formula I = (Ihi-Ilo)/(Bhi-Blo)*(C-Blo)+Ilo with the published integer band edges
WORKED = [
    ("pm25", 45, 75),     # 49/29*14+51  = 74.66
    ("pm25", 75, 149),    # 99/29*14+101 = 148.79
    ("pm25", 150, 323),   # 99/129*29+301 = 323.26
    ("pm10", 175, 150),   # 99/149*74+101 = 150.17
    ("pm10", 300, 250),   # 99/99*49+201
    ("no2", 100, 120),    # 99/99*19+101
    ("co", 1.5, 73),      # 49/0.9*0.4+51 = 72.78
    ("o3", 180, 229),     # 99/39*11+201 = 228.92
    ("so2", 30, 38),      # 50/40*30 = 37.5 -> half up
    ("nh3", 500, 126),    # 99/399*99+101 = 125.56
]


@pytest.mark.parametrize("pol,conc,expected", WORKED)
def test_cpcb_worked_examples(pol, conc, expected):
    assert naqi.round_half_up(naqi.sub_index(pol, conc)) == expected


@pytest.mark.parametrize("pol,conc,expected", [
    ("pm25", 0, 0), ("pm25", 30, 50), ("pm25", 31, 51), ("pm25", 60, 100), ("pm25", 61, 101), ("pm25", 90, 200),
    ("pm25", 91, 201), ("pm25", 120, 300), ("pm25", 121, 301), ("pm25", 250, 400), ("pm25", 251, 401),
    ("pm10", 50, 50), ("pm10", 100, 100), ("pm10", 250, 200), ("pm10", 350, 300), ("pm10", 430, 400),
    ("co", 1.0, 50), ("co", 2.0, 100), ("co", 10, 200), ("co", 17, 300), ("co", 34, 400),
    ("o3", 168, 200), ("o3", 208, 300), ("o3", 748, 400), ("so2", 380, 200), ("so2", 800, 300), ("nh3", 1200, 300),
])
def test_band_edges_hit_index_edges(pol, conc, expected):
    assert naqi.sub_index(pol, conc) == pytest.approx(expected)


def test_monotonic_across_gaps_and_capped():
    prev = -1.0
    for c10 in range(0, 4000):
        v = naqi.sub_index("pm25", c10 / 10)
        assert v >= prev - 1e-9
        prev = v
    assert naqi.sub_index("pm25", 999) == 500


@pytest.mark.parametrize("value,band", [(0, "good"), (50, "good"), (51, "satisfactory"), (100, "satisfactory"),
                                        (101, "moderate"), (200, "moderate"), (201, "poor"), (301, "very_poor"),
                                        (401, "severe"), (500, "severe")])
def test_band_names(value, band):
    assert naqi.band(value) == band


def test_compute_max_sub_index_and_sufficiency():
    r = naqi.compute({"pm25": 95, "pm10": 120, "no2": 30})
    assert r.dominant == "pm25" and r.value == 215 and r.band == "poor" and r.sufficient
    assert not naqi.compute({"pm25": 95, "pm10": 120}).sufficient          # < 3 pollutants
    assert not naqi.compute({"no2": 30, "so2": 10, "co": 1.0}).sufficient  # no PM
    assert naqi.compute({"pm10": 80, "no2": 30, "o3": 40, "pm25": None}).sufficient


T0 = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)


def _hours(values):
    return {T0 - timedelta(hours=k): v for k, v in enumerate(values) if v is not None}


def test_24h_mean_needs_16_hours():
    assert naqi.averaged("pm25", _hours([60] * 16), T0) == (60, 16)
    assert naqi.averaged("pm25", _hours([60] * 15), T0) == (None, 15)
    assert naqi.averaged("pm25", _hours([100] * 12 + [20] * 12), T0)[0] == 60
    old = {T0 - timedelta(hours=30 + k): 500 for k in range(10)}
    assert naqi.averaged("pm25", {**_hours([40] * 20), **old}, T0)[0] == 40  # only the last 24 h count


def test_8h_max_running_mean():
    vals = [10] * 24
    vals[4:12] = [90] * 8                                  # an 8 h block of 90 inside the day
    conc, used = naqi.averaged("o3", _hours(vals), T0)
    assert conc == 90 and used == 8
    sparse = _hours([50, None, None, 50, None, None, 50, None] * 3)
    assert naqi.averaged("co", sparse, T0) == (None, 0)    # no window with >= 6 valid hours


def test_rejects_bad_input():
    with pytest.raises(ValueError):
        naqi.sub_index("benzene", 1)
    with pytest.raises(ValueError):
        naqi.sub_index("pm25", -1)
    with pytest.raises(ValueError):
        naqi.compute({})
