"""B14 verification: DiD with matched control, bootstrap CI, before/after curves, weather check, explicit warnings."""
import math
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from vayunetra_intel import schemas as S
from vayunetra_intel.engines import verification as V

T0 = datetime(2026, 3, 1, 12, tzinfo=timezone.utc)


def series(base, effect=0.0, noise=3.0, seed=1, hours=range(-48, 24), phase=0.0):
    rng = np.random.default_rng(seed)
    out = []
    for k in hours:
        diurnal = 15 * math.sin((k + phase) / 24 * 2 * math.pi)
        out.append({"t": T0 + timedelta(hours=k), "value": base + diurnal + (effect if k >= 0 else 0) + rng.normal(0, noise)})
    return out


def test_did_recovers_a_known_effect_with_the_best_matched_control():
    treated = series(120, effect=-30, seed=1)
    cands = {"matched": series(90, seed=2), "unrelated": series(90, seed=3, phase=12, noise=20)}
    v = V.verify("treated", T0, treated, cands, normalised=[{"t": r["t"], "value": r["value"]} for r in treated])
    S.Verification.model_validate({"incident_id": "x", **v})
    assert v["method"] == "did" and v["control_ward"] == "matched"
    assert v["ci_low"] < -30 + 4 and v["ci_high"] > -30 - 4 and v["ci_high"] < 0
    assert abs(v["effect"] + 30) < 4
    assert len(v["before"]) == 48 and len(v["after"]) == 24
    p = v["after"][0]
    assert p["p10"] <= p["p50"] <= p["p90"] and p["observed"] < p["p50"]        # observed below counterfactual
    assert not any("interval includes zero" in w for w in v["warnings"])
    assert v["provenance"]["uncertainty"]["kind"] == "interval"


def test_common_shock_is_not_credited_to_the_actions():
    """Both wards fall by 25 (e.g. rain): DiD ≈ 0 even though before/after says −25."""
    v = V.verify("t", T0, series(120, effect=-25, seed=4), {"c": series(90, effect=-25, seed=5)})
    assert abs(v["effect"]) < 4 and any("includes zero" in w for w in v["warnings"])


def test_no_control_falls_back_to_before_after_with_warning():
    v = V.verify("t", T0, series(120, effect=-20), {})
    assert v["method"] == "before_after" and "control_ward" not in v
    assert any("No comparison ward" in w for w in v["warnings"])


def test_short_post_period_and_inputs_are_flagged():
    v = V.verify("t", T0, series(120, effect=-20, hours=range(-48, 6)), {"c": series(90, hours=range(-48, 6))},
                 origins={"replay"}, simulated=True)
    w = " ".join(v["warnings"])
    assert "Only 6 h of post-action data" in w and "replayed episode" in w and "simulated sensors" in w
    assert v["provenance"]["origin"] == "replay" and v["provenance"]["is_simulated"] is True


def test_weather_normalised_disagreement_is_a_warning():
    treated = series(120, effect=-20)
    rising = [{"t": r["t"], "value": 100 + (10 if r["t"] >= T0 else 0)} for r in treated]
    v = V.verify("t", T0, treated, {"c": series(90, seed=2)}, normalised=rising)
    assert any("weather-normalised trend moves the other way" in w for w in v["warnings"])


def test_bootstrap_is_deterministic():
    a = V.verify("t", T0, series(120, effect=-10), {"c": series(90, seed=2)})
    b = V.verify("t", T0, series(120, effect=-10), {"c": series(90, seed=2)})
    assert (a["ci_low"], a["ci_high"]) == (b["ci_low"], b["ci_high"])


def test_not_enough_data_raises():
    with pytest.raises(ValueError):
        V.verify("t", T0, series(120, hours=range(-48, 0)), {})


# ---------- API
def test_fixture_bhogi_incident_is_verified_live(client):
    r = client.get("/api/verification/inc_bhogi_mkg")
    v = S.Verification.model_validate(r.json())
    assert v.method == "did" and v.control_ward == "uppal" and v.effect < 0 and v.ci_high < 0
    assert any("replayed episode" in w for w in v.warnings)


def test_unapproved_incident_has_no_verification(client):
    r = client.get("/api/verification/inc_diwali_kkp")
    assert r.status_code == 404 and r.json()["error"]["code"] == "no_verification"


EVENT = {"id": "evt_b14", "ward_id": "kukatpally", "lat": 17.4849, "lng": 78.4138, "pollutant": "pm25",
         "value": 224.0, "baseline": 61.0, "z": 6.8, "detected_at": "2026-11-01T16:30:00Z",
         "station_ids": ["ls_kukatpally_01", "sanathnagar_tspcb"], "severity": "severe", "is_replay": True}


def test_approved_graph_incident_moves_to_verifying_with_honest_warnings(client):
    inc = client.post("/api/intel/dev/inject-event", json=EVENT).json()
    pf = client.get(f"/api/investigations/{inc['investigation_id']}").json()["portfolios"][0]
    client.post(f"/api/incidents/{inc['id']}/approve", json={"portfolio_id": pf["id"]})
    v = S.Verification.model_validate(client.get(f"/api/verification/{inc['id']}").json())
    assert v.treated_ward == "kukatpally" and v.after and v.before
    assert any("post-action data" in w for w in v.warnings)          # the replay clock leaves < 24 h after approval
    assert client.get(f"/api/incidents/{inc['id']}").json()["status"] == "verifying"
