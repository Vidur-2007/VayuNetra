"""B11: approve → resume → assignments → cited report → en/hi/te alerts (LLM + glossary check, template fallback)."""
import json
import re

import httpx
import pytest

from vayunetra_intel import schemas as S
from vayunetra_intel.ai.glossary import BAND, check_translation, compose
from vayunetra_intel.config import get_settings
from vayunetra_intel.store import store

EVENT = {"id": "evt_b11", "ward_id": "kukatpally", "lat": 17.4849, "lng": 78.4138, "pollutant": "pm25",
         "value": 224.0, "baseline": 61.0, "z": 6.8, "detected_at": "2026-10-10T16:30:00Z",
         "station_ids": ["ls_kukatpally_01", "sanathnagar_tspcb"], "severity": "severe", "is_replay": True}


def _approve(client, **over):
    inc = client.post("/api/intel/dev/inject-event", json={**EVENT, **over}).json()
    inv = client.get(f"/api/investigations/{inc['investigation_id']}").json()
    pf = inv["portfolios"][-1]
    done = client.post(f"/api/incidents/{inc['id']}/approve", json={"portfolio_id": pf["id"], "note": "approved"})
    assert done.status_code == 200, done.text
    return inc, pf, S.Investigation.model_validate(done.json())


def test_compose_is_deterministic_in_three_scripts():
    a = compose("kukatpally", 359, "very_poor", "other")
    assert a["en"].startswith("Kukatpally: air quality very poor (NAQI 359). Probable source: firecrackers")
    assert re.search(r"[ऀ-ॿ]", a["hi"]) and re.search(r"[ఀ-౿]", a["te"])
    for lang in ("hi", "te"):
        assert not check_translation(a["en"], a[lang], lang, "very_poor")


def test_glossary_check_catches_bad_translations():
    en = compose("kukatpally", 359, "very_poor", "other")["en"]
    assert "numbers changed" in check_translation(en, "కూకట్‌పల్లి: చాలా పేలవం NAQI 360", "te", "very_poor")
    assert any("NAQI" in p for p in check_translation(en, "కూకట్‌పల్లి చాలా పేలవం 359", "te", "very_poor"))
    assert any("band" in p for p in check_translation(en, "కూకట్‌పల్లి NAQI 359 మంచి", "te", "very_poor"))
    assert "not in the target script" in check_translation(en, f"Kukatpally {BAND['very_poor']['hi']} NAQI 359", "te",
                                                           "very_poor")


def test_approval_resumes_graph_and_produces_cited_report_and_alerts(client):
    inc, pf, inv = _approve(client)
    assert inv.status == "finished" and inv.steps[-1].kind == "run_finished"
    rep = inv.report
    assert rep.citations and all(c.url.startswith("https://") and c.title for c in rep.citations)
    md = rep.markdown
    assert "## Approved actions" in md and "## Basis" in md and "[R1]" in md
    assert all(c.url in md for c in rep.citations)
    assert "caused by" not in md.lower() and "Leading hypothesis" in md
    for lang, script in (("hi", r"[ऀ-ॿ]"), ("te", r"[ఀ-౿]")):
        text = getattr(rep.alerts, lang)
        assert re.search(script, text) and "NAQI" in text
    ready = next(s for s in inv.steps if s.kind == "report_ready")
    assert ready.output["plan"] == "deterministic" and ready.output["alerts"] == "template"     # LLMs off in tests
    asg = [a for a in store.assignments if a["incident_id"] == inc["id"]]
    assert [a["action_id"] for a in asg] == pf["actions"]
    for a in asg:
        S.Assignment.model_validate(a)
        assert a["department"] in md
    assert client.get(f"/api/incidents/{inc['id']}").json()["status"] == "action_assigned"
    alerts = client.get(f"/api/alerts?ward_id={inc['ward_id']}&audience=citizen").json()
    mine = [a for a in alerts if a.get("incident_id") == inc["id"]]
    assert mine and mine[0]["message"] == rep.alerts.model_dump()
    assert client.post(f"/api/incidents/{inc['id']}/close").json()["status"] == "closed"


class FakeLLM:
    def __init__(self, monkeypatch, report_md=None, translation=None):
        self.report_md, self.translation = report_md, translation
        monkeypatch.setattr(httpx, "post", self.post)

    def post(self, url, json=None, headers=None, timeout=None, **kw):
        prompt = json["contents"][0]["parts"][0]["text"]
        if "approved action plan" in prompt:
            body = {"markdown": self.report_md}
        elif "Translate this public air-quality alert" in prompt:
            en = prompt.split("English: <<<")[1].split(">>>")[0]
            body = self.translation(en)
        elif "explain ranked probable" in prompt:
            body = {"explanations": []}
        elif "check investigation text" in prompt:
            body = {"ok": True, "problems": []}
        else:
            body = {"next": ["data_agent"], "reason": "plan"}
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"candidates": [{"content": {"parts": [{"text": __import__("json").dumps(body)}]}}]})


@pytest.fixture
def gemini(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "gemini_api_key", "k")
    monkeypatch.setattr(s, "groq_api_key", "")


def _good_translation(en):
    num = re.search(r"NAQI (\d+)", en).group(1)
    band = next(k for k, v in BAND.items() if f"quality {v['en']} (" in en)
    return {"hi": f"कुकटपल्ली: वायु {BAND[band]['hi']} (NAQI {num})।", "te": f"కూకట్‌పల్లి: గాలి {BAND[band]['te']} (NAQI {num})."}


def test_llm_report_and_translation_used_when_they_pass_checks(client, gemini, monkeypatch):
    FakeLLM(monkeypatch, report_md="## Situation\nLeading hypothesis: festival smoke is probable [R1].\n## Basis\n[R1] see list",
            translation=_good_translation)
    _, _, inv = _approve(client, id="evt_b11_llm", detected_at="2026-10-11T16:30:00Z")
    ready = next(s for s in inv.steps if s.kind == "report_ready")
    assert ready.output["plan"] == "llm" and ready.output["alerts"] == "hi:llm,te:llm"
    assert inv.report.alerts.te.startswith("కూకట్‌పల్లి: గాలి")


def test_llm_report_with_invented_number_or_citation_is_replaced(client, gemini, monkeypatch):
    def bad_translation(en):
        t = _good_translation(en)
        return {"hi": t["hi"], "te": t["te"].replace("NAQI ", "NAQI 1")}           # changes the number
    FakeLLM(monkeypatch, report_md="## Situation\nPM2.5 will fall by 87 % [R9].", translation=bad_translation)
    _, _, inv = _approve(client, id="evt_b11_bad", ward_id="kukatpally_east", detected_at="2026-10-12T16:30:00Z")
    ready = next(s for s in inv.steps if s.kind == "report_ready")
    assert ready.output["plan"] == "deterministic" and ready.output["alerts"] == "hi:llm,te:template"
    assert "87 %" not in inv.report.markdown and "[R9]" not in inv.report.markdown
    json.dumps(ready.output)
