"""B16 assistant: ward resolution, tool use, cited answers in en/hi/te, numbers only from tools, SSE format."""
import json
import re

import httpx

from vayunetra_intel.agents.assistant import answer, resolve_ward
from vayunetra_intel.ai.fallbacks import check_wording, numbers_in
from vayunetra_intel.config import get_settings
from vayunetra_intel.store import store


def _sse(client, question, lang, ward_id=None):
    body = {"question": question, "lang": lang, **({"ward_id": ward_id} if ward_id else {})}
    with client.stream("POST", "/api/assistant/ask", json=body) as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        msgs = [json.loads(b.split("data: ", 1)[1]) for b in "".join(r.iter_text()).split("\n\n") if "data: " in b]
    return "".join(m["delta"] for m in msgs[:-1]), msgs[-1]


def test_why_kukatpally_is_answered_with_citations(client):
    text, done = _sse(client, "Why did the air get worse in Kukatpally?", "en")
    assert done["done"] is True and done["ward_id"] == "kukatpally"
    assert {"incident_hypotheses", "get_naqi"} <= set(done["tools_used"])
    kinds = {c["kind"] for c in done["citations"]}
    assert {"tool", "evidence"} <= kinds
    ev_ids = [c["id"] for c in done["citations"] if c["kind"] == "evidence"]
    assert all(f"[{e}]" in text for e in ev_ids[:3])
    assert "leading hypothesis" in text.lower() and "caused by" not in text.lower()
    assert "NAQI 359" in text


def test_telugu_and_hindi_questions_get_answers_in_their_script(client):
    te, done_te = _sse(client, "కూకట్‌పల్లిలో గాలి ఎందుకు చెడిపోయింది?", "te")
    assert done_te["ward_id"] == "kukatpally" and re.search(r"[ఀ-౿]", te) and "కూకట్‌పల్లి" in te
    hi, done_hi = _sse(client, "कुकटपल्ली में हवा क्यों खराब हुई?", "hi")
    assert re.search(r"[ऀ-ॿ]", hi) and "कुकटपल्ली" in hi and done_hi["citations"]


def test_regulation_question_cites_title_and_url(client):
    text, done = _sse(client, "What is the 24-hour PM2.5 standard in India?", "en")
    regs = [c for c in done["citations"] if c["kind"] == "regulation"]
    assert regs and all(c["url"].startswith("https://") and c["title"] for c in regs)
    assert "60" in text


def test_numbers_come_only_from_tool_results(client):
    r = answer("Why did the air get worse in Kukatpally?", "en", None, store)
    assert r["answer_source"] == "deterministic"
    nums = {float(n) for n in numbers_in(r["answer"])}
    assert nums <= {359.0, 45.0, 65.0, 2.5, 10.0, 24.0} | {float(n) for n in numbers_in(json.dumps(r))}


def test_llm_answer_with_invented_number_is_replaced(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "gemini_api_key", "k")
    monkeypatch.setattr(s, "groq_api_key", "")

    def post(url, json=None, headers=None, timeout=None, **kw):
        p = json["contents"][0]["parts"][0]["text"]
        if "Choose the tools" in p:
            body = {"tools": [{"name": "get_naqi", "args": {}}, {"name": "drop_tables", "args": {}}]}
        else:
            body = {"answer": "Kukatpally NAQI is 512, caused by a factory.", "citations": ["get_naqi"]}
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"candidates": [{"content": {"parts": [{"text": __import__("json").dumps(body)}]}}]})
    monkeypatch.setattr(httpx, "post", post)
    r = answer("How is the air in Kukatpally right now?", "en", None, store)
    assert "drop_tables" not in r["tools_used"] and r["tool_plan_llm"] is True     # LLM picks, registry validates
    assert r["answer_source"] == "deterministic" and "512" not in r["answer"] and "caused by" not in r["answer"]
    assert check_wording(r["answer"], [359])["ok"]


def test_ward_resolution_prefers_explicit_ward_then_named_ward(client):
    assert resolve_ward("anything", "uppal", store)["ward_id"] == "uppal"
    assert resolve_ward("air in Malkajgiri?", None, store)["ward_id"] == "malkajgiri"
    assert resolve_ward("how is the air?", None, store)["ward_id"] == "kukatpally"     # most severe open incident
