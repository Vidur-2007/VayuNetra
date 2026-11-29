"""B15 daily brief: live facts, citations, honest numbers, three-language alert."""
import re

import httpx

from vayunetra_intel import schemas as S
from vayunetra_intel.agents.brief import facts
from vayunetra_intel.config import get_settings
from vayunetra_intel.store import store


def test_brief_is_a_cited_one_pager_from_live_state(client):
    r = client.get("/api/brief/today")
    rep = S.Report.model_validate(r.json())
    md = rep.markdown
    assert md.startswith("# Hyderabad air brief") and "[S1]" in md
    assert rep.citations and all(c.url in md for c in rep.citations)
    assert "Kukatpally" in md and "leading hypothesis" in md                   # the open Diwali fixture incident
    assert rep.incident_id == "inc_diwali_kkp"
    assert re.search(r"[ఀ-౿]", rep.alerts.te) and "NAQI" in rep.alerts.te
    assert len(md.splitlines()) < 40


def test_facts_reflect_actions_and_verification(client):
    client.post("/api/incidents/inc_diwali_kkp/assign", json={"portfolio_id": "pf_diwali_300k"})
    client.get("/api/verification/inc_bhogi_mkg")
    f = facts(store)
    assert f["actions_under_way"] >= 1 and f["departments"]
    assert f["verifications"] and f["verifications"][0]["control_ward"] == "uppal"
    md = client.get("/api/brief/today").json()["markdown"]
    assert "Actions under way" in md and "Latest verification" in md


def test_llm_brief_with_invented_number_is_replaced(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "groq_api_key", "k")
    monkeypatch.setattr(s, "gemini_api_key", "")

    def post(url, json=None, headers=None, timeout=None, **kw):
        body = {"markdown": "# Brief\nPM2.5 will drop 73 % tomorrow [S1]."}
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"choices": [{"message": {"content": __import__("json").dumps(body)}}]})
    monkeypatch.setattr(httpx, "post", post)
    md = client.get("/api/brief/today").json()["markdown"]
    assert "73 %" not in md and md.startswith("# Hyderabad air brief")
