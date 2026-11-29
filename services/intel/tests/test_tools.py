"""B1 tools with stub ports (Diwali 2025 Kukatpally fixture)."""
import json

import pytest

from vayunetra_intel import schemas as S
from vayunetra_intel.engines import geo
from vayunetra_intel.tools import TOOLS, call

KKP = {"lat": 17.4849, "lng": 78.4138}
SPEC_TOOLS = {"get_readings", "get_naqi", "get_station_health", "get_weather", "get_wind", "back_trajectory",
              "nearby_features", "get_fires", "traffic_load", "citizen_reports_near", "forecast", "episode_risk",
              "find_hotspots", "search_regulations"}


def _ev_ok(out):
    for e in out.evidence:
        S.Evidence.model_validate(e.model_dump())
        assert e.id.startswith("ev_") and e.provenance.provider and e.provenance.generated_at
        assert "caused by" not in e.summary.lower()
    json.dumps(out.summary(), default=str)          # step output is JSON-serialisable


def test_registry_has_every_spec_tool():
    assert set(TOOLS) == SPEC_TOOLS
    assert all(t.description for t in TOOLS.values())


def test_get_readings_summarises_the_rise():
    out = call("get_readings", **KKP, radius_km=5, hours=24)
    pm = out.data["pollutants"]["pm25"]
    assert pm["rise"] > 1.5 and pm["stations_rose"] >= 2
    assert 0.6 < out.data["pm25_pm10_ratio"] < 0.9          # combustion-like
    assert out.ms >= 0 and "_readings" not in out.summary()
    _ev_ok(out)


def test_station_health_confirms_real_event():
    out = call("get_station_health", **KKP, station_ids=["ls_kukatpally_01", "sanathnagar_tspcb"])
    assert out.data["real_event"] is True and "sanathnagar_tspcb" in out.data["reference_rose"]
    assert out.data["stations"]["ls_sanathnagar_03"]["health"] == "flatline"
    assert out.evidence[0].kind == "neighbour_station"
    _ev_ok(out)


def test_station_health_dismisses_faulty_event_station():
    out = call("get_station_health", lat=17.4590, lng=78.4340, station_ids=["ls_sanathnagar_03"])
    assert out.data["real_event"] is False and "flatline" in out.data["dismiss_reason"]


def test_weather_wind_and_trajectory():
    w = call("get_weather", **KKP)
    assert w.data["wind_speed_ms"] < 1.5
    wind = call("get_wind", **KKP, hours=6)
    assert wind.data["calm_hours"] >= 3 and wind.evidence[0].kind == "wind"
    assert "trapped" in wind.evidence[0].summary
    traj = call("back_trajectory", **KKP, hours=6)
    assert traj.data["local"] is True and traj.data["max_distance_km"] < 20
    assert len(traj.data["path"]) == 7
    assert geo.angle_diff(traj.data["origin_bearing_deg"], wind.data["mean_dir_deg"]) < 30   # air came from upwind
    _ev_ok(traj)


def test_nearby_features_marks_upwind_and_hides_names():
    out = call("nearby_features", **KKP, radius_km=2, kinds=["construction", "industrial", "roads_major"],
               wind_from_deg=318)
    assert out.data["counts"]["construction"] == 2 and out.data["upwind"]["construction"] >= 1
    for e in out.evidence:
        assert "OSM" not in e.summary and "Balanagar" not in e.summary     # never a named facility
    _ev_ok(out)


def test_fires_none_nearby():
    out = call("get_fires", **KKP, radius_km=25, hours=24, wind_from_deg=318)
    assert out.data["count"] == 0 and "no active fire" in out.evidence[0].summary
    assert out.evidence[0].provenance.origin == "replay"       # stub data never pretends to be live


def test_traffic_is_always_labelled_simulated():
    out = call("traffic_load", **KKP, roads_major=2)
    e = out.evidence[0]
    assert out.data["simulated"] and e.provenance.is_simulated and e.provenance.origin == "simulated"
    assert out.data["rush_hour"] is False          # 22:00 IST
    assert call("traffic_load", **KKP).data == out.data | {"roads_major": None}   # deterministic


def test_citizen_reports_near(client):
    out = call("citizen_reports_near", **KKP, radius_km=2, hours=2)
    assert out.data["count"] == 2           # the third fixture report is a duplicate
    e = out.evidence[0]
    assert "waste_burning" in e.supports and e.kind == "citizen_report"


def test_forecast_episode_hotspots():
    f = call("forecast", kind="ward", id="kukatpally", pollutant="pm25")
    assert f.data["points"] == 24 and f.data["peak_p50"] > 150
    assert call("episode_risk", ward_id="kukatpally").data["graded_stage"] == "II"
    assert call("episode_risk", ward_id="nowhere").data["episode"] is None
    h = call("find_hotspots", **KKP)
    assert h.data["nearest"] == "hs_kukatpally_1" and h.data["nearest_km"] < 0.5
    assert call("get_naqi", ward_id="kukatpally").data["naqi"]["band"] == "very_poor"


def test_search_regulations_cites_title_and_url():
    out = call("search_regulations", query="PM2.5 24-hour standard limit")
    assert out.data["hits"][0]["doc_id"] == "naaqs_2009"
    assert all(c["url"].startswith("https://") for c in out.data["citations"])
    assert "60 µg/m³" in out.evidence[0].summary
    assert call("search_regulations", query="GRAP stage construction dust").data["hits"][0]["doc_id"] == "grap"
    assert call("search_regulations", query="zzzq").data["hits"] == []


@pytest.mark.parametrize("dt,expected", [("2025-10-20T16:30:00+00:00", "Diwali"), ("2026-01-14T01:30:00+00:00", "Bhogi"),
                                         ("2025-10-20T06:00:00+00:00", None), ("2025-10-20T20:00:00+00:00", "Diwali")])
def test_festival_calendar(dt, expected):
    from datetime import datetime
    f = geo.festival_at(datetime.fromisoformat(dt))
    assert (f[0] if f else None) == expected
