"""NAQI engine (used to build consistent fixtures; full CPCB example suite comes with A4)."""
import pytest

from vayunetra_api.engines import naqi


@pytest.mark.parametrize("pol,conc,expected", [
    ("pm25", 0, 0), ("pm25", 30, 50), ("pm25", 60, 100), ("pm25", 90, 200), ("pm25", 120, 300), ("pm25", 250, 400),
    ("pm10", 50, 50), ("pm10", 100, 100), ("pm10", 250, 200), ("pm10", 350, 300), ("pm10", 430, 400),
    ("no2", 80, 100), ("o3", 168, 200), ("co", 2.0, 100), ("so2", 380, 200), ("nh3", 1200, 300),
    ("pm25", 45, 75), ("pm10", 175, 150),
])
def test_sub_index_at_cpcb_breakpoints(pol, conc, expected):
    assert naqi.sub_index(pol, conc) == pytest.approx(expected)


def test_capped_at_500():
    assert naqi.sub_index("pm25", 999) == 500


@pytest.mark.parametrize("value,band", [(0, "good"), (50, "good"), (51, "satisfactory"), (100, "satisfactory"),
                                        (101, "moderate"), (200, "moderate"), (201, "poor"), (301, "very_poor"),
                                        (401, "severe"), (500, "severe")])
def test_band_edges(value, band):
    assert naqi.band(value) == band


def test_compute_max_sub_index_and_sufficiency():
    r = naqi.compute({"pm25": 95, "pm10": 120, "no2": 30})
    assert r.dominant == "pm25" and r.value == round(naqi.sub_index("pm25", 95)) and r.band == "poor"
    assert r.sufficient
    assert not naqi.compute({"pm25": 95, "pm10": 120}).sufficient          # < 3 pollutants
    assert not naqi.compute({"no2": 30, "so2": 10, "co": 1.0}).sufficient  # no PM


def test_rejects_bad_input():
    with pytest.raises(ValueError):
        naqi.sub_index("benzene", 1)
    with pytest.raises(ValueError):
        naqi.sub_index("pm25", -1)
    with pytest.raises(ValueError):
        naqi.compute({})
