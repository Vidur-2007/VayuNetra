"""B7 action catalogue: 14 spec actions, every number an assumption with a basis note."""
from vayunetra_intel import schemas as S
from vayunetra_intel.engines import actions as A

SPEC = {"act_water_sprinkling", "act_construction_control", "act_mechanised_sweeping", "act_no_idling",
        "act_traffic_diversion", "act_heavy_vehicle_restriction", "act_burning_patrol", "act_garbage_pickup",
        "act_industrial_inspection", "act_industrial_shift", "act_ban_notice", "act_school_advisory",
        "act_public_advisory", "act_puc_checks"}


def test_catalogue_has_the_14_spec_actions():
    cat = A.catalogue()
    assert len(cat) == 14 and {a["id"] for a in cat} == SPEC


def test_every_action_is_an_honest_assumption():
    for a in A.catalogue():
        S.Action.model_validate(a)
        assert a["is_assumption"] is True and len(a["note"]) > 30, a["id"]
        assert 0 <= a["effect_low"] <= a["effect_high"] <= 1
        assert a["cost_inr"] > 0 and a["lead_time_h"] > 0 and a["department"]
        if not a["targets"]:
            assert a["effect_high"] == 0 and "exposure" in a["note"]          # advisories reduce exposure only


def test_planning_assumptions_reference_real_actions():
    p = A.planning()
    ids = SPEC
    assert set(p["active_hours"]) == ids
    assert all(x in ids for grp in p["exclusive_groups"] for x in grp)
    assert set(p["exposure_weight"]) <= ids
    depts = {a["department"] for a in A.catalogue()}
    assert set(p["department_capacity"]) <= depts


def test_endpoint_serves_the_catalogue(client):
    rows = client.get("/api/mitigation/actions").json()
    assert {r["id"] for r in rows} == SPEC
    for r in rows:
        S.Action.model_validate(r)
