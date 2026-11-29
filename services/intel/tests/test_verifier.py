"""B10 verifier: ≥ 2 independent evidence kinds, numbers must exist in evidence, honest wording, bounded loops."""
import json

import httpx

from vayunetra_intel.agents.verify import allowed_numbers, verify
from vayunetra_intel.ai.fallbacks import check_wording
from vayunetra_intel.config import get_settings
from vayunetra_intel.store import store


def ev(i, kind, value=None, summary="x"):
    return {"id": i, "kind": kind, "summary": summary, "value": value, "supports": [], "contradicts": [],
            "provenance": {}}


def hyp(src, rank, ids, text=None, lo=40, hi=60):
    return {"source": src, "rank": rank, "contribution_low": lo, "contribution_high": hi, "strength": "medium",
            "evidence_for": ids, "evidence_against": [], "missing": ["x"], "explanation": text}


EVID = [ev("e1", "pollutant_ratio", 0.78, "ratio 0.78"), ev("e2", "timing", 22.0), ev("e3", "pollutant_ratio", 2.6),
        ev("e4", "citizen_report", 3.0)]


def test_hypothesis_needs_two_independent_kinds():
    st = {"evidence": EVID, "attribution": {"hypotheses": [hyp("other", 1, ["e1", "e2"]), hyp("traffic", 2, ["e1", "e3"])]}}
    d = verify(st, use_llm=False)
    assert [r["source"] for r in d["rejected"]] == ["traffic"]          # two ids but one kind
    assert d["kept"] == ["other"] and d["sufficient"] is True and d["ok"] is False


def test_rejected_leading_hypothesis_is_insufficient():
    st = {"evidence": EVID, "attribution": {"hypotheses": [hyp("traffic", 1, ["e1", "e3"]), hyp("other", 2, ["e1", "e2"])]}}
    d = verify(st, use_llm=False)
    assert d["sufficient"] is False and any(p["reason"] == "insufficient_evidence" for p in d["problems"])
    assert d["hypotheses"][0]["source"] == "other" and d["hypotheses"][0]["rank"] == 1   # re-ranked


def test_numbers_must_exist_in_evidence():
    good = hyp("other", 1, ["e1", "e2"], "Leading hypothesis: fireworks, ratio 0.78 [e1], 40–60 %.")
    bad = hyp("other", 1, ["e1", "e2"], "Leading hypothesis: fireworks, ratio 0.91 [e1].")
    assert verify({"evidence": EVID, "attribution": {"hypotheses": [good]}}, use_llm=False)["sufficient"]
    d = verify({"evidence": EVID, "attribution": {"hypotheses": [bad]}}, use_llm=False)
    assert d["text_problems"] == 1 and d["problems"][0]["reason"] == "unsupported_number"
    assert 0.78 in allowed_numbers({"evidence": EVID})


def test_wording_rules():
    for text, reason in (("Fireworks caused by Diwali [e1].", "certainty"),
                         ("Source apportionment shows fireworks [e1].", "apportionment"),
                         ("Smoke from Sri Balaji Chemicals Ltd is probable [e1].", "named_entity")):
        d = verify({"evidence": EVID, "attribution": {"hypotheses": [hyp("other", 1, ["e1", "e2"], text)]}}, use_llm=False)
        assert d["problems"][0]["reason"] == reason


def test_unknown_evidence_ids_are_insufficient():
    d = verify({"evidence": EVID, "attribution": {"hypotheses": [hyp("other", 1, ["e1", "e2", "nope"])]}}, use_llm=False)
    assert d["sufficient"] is False


def test_llm_wording_check_is_used_when_available(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "groq_api_key", "k")
    monkeypatch.setattr(s, "gemini_api_key", "")

    def post(url, json=None, headers=None, timeout=None, **kw):
        body = {"ok": False, "problems": [{"sentence": "Smoke from the big plant", "reason": "named_entity"}]}
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"choices": [{"message": {"content": __import__("json").dumps(body)}}]})
    monkeypatch.setattr(httpx, "post", post)
    d = verify({"evidence": EVID, "attribution": {"hypotheses": [hyp("other", 1, ["e1", "e2"], "Smoke from the big plant.")]}})
    assert d["text_problems"] == 1 and d["problems"][0]["by"] == "llm"


EVENT = {"id": "evt_b10", "ward_id": "kukatpally", "lat": 17.4849, "lng": 78.4138, "pollutant": "pm25",
         "value": 224.0, "baseline": 61.0, "z": 6.8, "detected_at": "2026-10-01T16:30:00Z",
         "station_ids": ["ls_kukatpally_01", "sanathnagar_tspcb"], "severity": "severe", "is_replay": True}


def test_diwali_run_keeps_only_well_supported_hypotheses(client):
    inc = client.post("/api/intel/dev/inject-event", json=EVENT).json()
    inv = store.investigations[inc["investigation_id"]]
    by_id = {e["id"]: e for e in inv["evidence"]}
    assert inv["hypotheses"] and [h["rank"] for h in inv["hypotheses"]] == list(range(1, len(inv["hypotheses"]) + 1))
    for h in inv["hypotheses"]:
        assert len({by_id[i]["kind"] for i in h["evidence_for"]}) >= 2, h["source"]
        # checklist: no number in any text that is absent from evidence / engine output
        assert check_wording(h["explanation"], allowed_numbers({"evidence": inv["evidence"]}, h))["ok"], h["explanation"]
    decisions = [s["output"] for s in inv["steps"] if s["kind"] == "verifier_decision"]
    assert decisions[-1]["action"] in ("accept", "accept_after_rejections")
    assert "traffic" in {r["source"] for r in decisions[-1]["rejected"]}    # NO2/CO/ratio = one evidence kind
    kept = {h["source"] for h in inv["hypotheses"]}
    from vayunetra_intel.engines.actions import by_id as acts
    for p in inv["portfolios"]:                                             # re-planned on verified sources only
        targeted = {c for a in p["actions"] for c in acts()[a]["targets"]}
        assert targeted <= kept | {"biomass_burning", "road_dust", "construction_dust"} or not targeted


def test_loops_are_bounded(client, monkeypatch):
    """A leading hypothesis that can never get a second evidence kind: two loops, then accept what survives."""
    from vayunetra_intel.agents import verify as V
    monkeypatch.setattr(V, "MIN_KINDS", 99)                     # nothing can pass
    inc = client.post("/api/intel/dev/inject-event", json={**EVENT, "id": "evt_b10_loop",
                                                           "detected_at": "2026-10-02T16:30:00Z"}).json()
    inv = store.investigations[inc["investigation_id"]]
    decisions = [s["output"] for s in inv["steps"] if s["kind"] == "verifier_decision"]
    assert [d["action"] for d in decisions] == ["loop", "loop", "no_hypothesis_met_the_evidence_bar"]
    assert inv["status"] == "awaiting_approval" and inv["hypotheses"] == []
    json.dumps(decisions)
