"""B2 evidence fusion: deterministic, one scenario per source category, plus the real stub context."""
import pytest

from vayunetra_intel import schemas as S
from vayunetra_intel.engines.evidence import build_context, feature_vector, fuse
from vayunetra_intel.tools import call

DAY = "2025-11-12T06:00:00Z"        # 11:30 IST, not rush hour, no festival
RUSH = "2025-11-12T13:00:00Z"       # 18:30 IST
NIGHT = "2025-11-12T18:00:00Z"      # 23:30 IST
DIWALI = "2025-10-20T16:30:00Z"     # 22:00 IST Diwali
BHOGI = "2026-01-14T01:30:00Z"      # 07:00 IST Bhogi


def ctx(clock=DAY, ratio=0.55, rises=None, wind=2.5, calm=0, rh=60, traj_km=15, local_traj=True,
        regional=None, features=(), fires=None, traffic=None, citizen=None):
    rises = {"pm25": 2.0, "pm10": 1.8, "no2": 1.05, "co": 1.1, "so2": 1.0, **(rises or {})}
    local = {"stations": ["a", "b"], "pm25_pm10_ratio": ratio,
             "pollutants": {p: {"rise": r} for p, r in rises.items()}}
    reg = {"station_rise": {"a": 2.0, "b": 2.0, **(regional or {})}}
    feats = [{"kind": k, "distance_km": d, "upwind": u, "lat": 17.4, "lng": 78.4} for k, d, u in features]
    return build_context(
        clock=clock, local=local, regional=reg,
        wind={"hours": 6, "mean_speed_ms": wind, "calm_hours": calm, "min_blh_m": 600, "rh": rh},
        trajectory={"max_distance_km": traj_km, "local": local_traj}, features={"features": feats},
        fires=fires or {"count": 0, "upwind_count": 0, "radius_km": 25}, traffic=traffic or {"ratio": 1.0, "simulated": True},
        citizen=citizen or {"count": 0, "kinds": {}},
        inputs={"readings": "ev_readings", "origins": ["observed"]})


SCENARIOS = {
    "traffic": ctx(RUSH, ratio=0.64, rises={"no2": 1.7, "co": 1.4}, traffic={"ratio": 1.4, "simulated": True}),
    "construction_dust": ctx(ratio=0.33, rises={"pm10": 2.6, "pm25": 1.6}, features=[("construction", 0.8, True)]),
    "industry": ctx(ratio=0.55, rises={"so2": 2.4}, features=[("industrial", 2.0, True)]),
    "waste_burning": ctx(NIGHT, ratio=0.74, rises={"co": 1.5},
                         citizen={"count": 3, "kinds": {"burning": 3}}),
    "biomass_burning": ctx(ratio=0.76, rises={"co": 1.9}, fires={"count": 2, "upwind_count": 2, "radius_km": 25}),
    "road_dust": ctx(ratio=0.36, wind=3.0, features=[("roads_major", 0.4, False), ("roads_major", 0.7, False)]),
    "natural_dust": ctx(ratio=0.28, wind=7.5, rh=30, rises={"pm10": 3.0, "pm25": 1.6}),
    "regional_transport": ctx(ratio=0.52, wind=3.5, traj_km=60, local_traj=False,
                              regional={"c": 2.1, "d": 1.9, "e": 1.7}),
    "household": ctx(NIGHT, ratio=0.72, rises={"co": 1.4}, wind=0.8, calm=5),
    "other": ctx(DIWALI, ratio=0.78, rises={"co": 2.0}, wind=0.6, calm=6),
}


def _citizen_extra(c):
    if not c["citizen"]["count"]:
        return []
    return [S.Evidence.model_validate({
        "id": "ev_citizen", "kind": "citizen_report", "summary": "3 citizen reports of burning",
        "supports": ["waste_burning", "biomass_burning"], "contradicts": [], "value": 3.0,
        "provenance": {"origin": "observed", "provider": "citizen-reports", "is_simulated": False,
                       "generated_at": DAY, "resolution": "station", "uncertainty": {"kind": "strength", "level": "medium"}}})]


@pytest.mark.parametrize("category", sorted(SCENARIOS))
def test_each_category_leads_its_scenario(category):
    c = SCENARIOS[category]
    fu = fuse(c, _citizen_extra(c))
    top = max(fu.probs, key=fu.probs.get)
    assert top == category, (category, sorted(fu.scores.items(), key=lambda x: -x[1])[:3])
    assert fu.evidence_for[category], "leading source must cite evidence"


@pytest.mark.parametrize("category", sorted(SCENARIOS))
def test_same_input_same_output(category):
    a = fuse(SCENARIOS[category]).to_dict()
    b = fuse(SCENARIOS[category]).to_dict()
    assert a == b


def test_evidence_is_contract_valid_with_provenance_and_ids():
    for c in SCENARIOS.values():
        fu = fuse(c)
        ids = [e.id for e in fu.evidence]
        assert len(ids) == len(set(ids))
        for e in fu.evidence:
            S.Evidence.model_validate(e.model_dump())
            assert e.provenance.uncertainty.kind == "strength" and e.provenance.uncertainty.level
            assert e.supports or e.contradicts
            low = e.summary.lower()
            assert "caused by" not in low and "apportionment" not in low
        assert abs(sum(fu.probs.values()) - 1) < 1e-3


def test_simulated_inputs_stay_flagged():
    fu = fuse(SCENARIOS["traffic"])
    load = next(e for e in fu.evidence if e.id == "ev_sig_traffic_load")
    assert load.provenance.is_simulated is True


def test_missing_evidence_lists():
    fu = fuse(SCENARIOS["traffic"])
    assert any("simulated" in m for m in fu.missing["traffic"])
    assert any("AOD" in m for m in fu.missing["regional_transport"])


def test_feature_vector_handles_missing_data():
    c = build_context(clock=DAY, local={})
    f = feature_vector(c)
    assert f["ratio_pm"] != f["ratio_pm"]          # NaN when unknown
    assert fuse(c).probs                           # still scores without crashing


def test_stub_diwali_context_points_to_festival_smoke():
    lat, lng = 17.4849, 78.4138
    local = call("get_readings", lat=lat, lng=lng, radius_km=5, hours=24)
    regional = call("get_readings", lat=lat, lng=lng, radius_km=15, hours=24)
    wind = call("get_wind", lat=lat, lng=lng, hours=6)
    traj = call("back_trajectory", lat=lat, lng=lng, hours=6)
    feats = call("nearby_features", lat=lat, lng=lng, radius_km=3, kinds=["construction", "industrial", "roads_major"],
                 wind_from_deg=wind.data["mean_dir_deg"])
    fires = call("get_fires", lat=lat, lng=lng, radius_km=25, hours=24, wind_from_deg=wind.data["mean_dir_deg"])
    traffic = call("traffic_load", lat=lat, lng=lng)
    c = build_context(clock="2025-10-20T16:30:00Z", local=local.summary(), regional=regional.summary(),
                      wind=wind.summary(), trajectory=traj.summary(), features=feats.data, fires=fires.data,
                      traffic=traffic.data, citizen={"count": 0, "kinds": {}})
    fu = fuse(c)
    ranked = sorted(fu.probs, key=fu.probs.get, reverse=True)
    assert ranked[0] == "other"
    assert "regional_transport" in {c for e in fu.evidence for c in e.contradicts}
    assert "biomass_burning" in fu.evidence_against and fu.evidence_against["biomass_burning"]
