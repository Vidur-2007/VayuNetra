"""LLM gateway (master §6.2) with providers mocked at httpx.post — no network, no real keys."""
import json

import httpx
import pytest
from sqlalchemy import delete, select

from vayunetra_intel.ai import gateway, prompts
from vayunetra_intel.ai.fallbacks import FALLBACKS, TASK_SCHEMAS, Explanations, Translation, check_wording
from vayunetra_intel.config import get_settings
from vayunetra_intel.db import ai_cache, ai_calls, session_scope


class FakeHTTP:
    """Stands in for httpx.post. Each provider follows a script of outcomes: a dict/str answer,
    'timeout', 'network', or an HTTP status int."""

    def __init__(self, monkeypatch, gemini=None, groq=None):
        self.script = {"gemini": list(gemini or []), "groq": list(groq or [])}
        self.calls = []
        monkeypatch.setattr(httpx, "post", self.post)

    def post(self, url, json=None, headers=None, timeout=None, **kw):
        req = httpx.Request("POST", url)
        provider = "gemini" if "generativelanguage" in url else "groq"
        self.calls.append({"provider": provider, "url": url, "json": json, "headers": headers})
        outcome = self.script[provider].pop(0) if self.script[provider] else 500
        if outcome == "timeout":
            raise httpx.ReadTimeout("timed out", request=req)
        if outcome == "network":
            raise httpx.ConnectError("refused", request=req)
        if isinstance(outcome, int):
            return httpx.Response(outcome, json={"error": "x"}, request=req)
        text = outcome if isinstance(outcome, str) else _json(outcome)
        if provider == "gemini":
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]}, request=req)
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}]}, request=req)

    def providers(self):
        return [c["provider"] for c in self.calls]

    def prompt(self, i):
        j = self.calls[i]["json"]
        return j["contents"][0]["parts"][0]["text"] if "contents" in j else j["messages"][1]["content"]


def _json(v):
    return json.dumps(v)


TR = {"hi": "नमस्ते", "te": "నమస్తే"}


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    s = get_settings()
    for k, v in (("gemini_api_key", "test-gemini-key"), ("groq_api_key", "test-groq-key"),
                 ("force_fail_gemini", False), ("force_fail_groq", False), ("demo_mode", False)):
        monkeypatch.setattr(s, k, v)
    monkeypatch.setattr(gateway.time, "sleep", lambda _s: None)
    with session_scope() as db:
        db.execute(delete(ai_cache))
        db.execute(delete(ai_calls))
    return s


def _calls():
    with session_scope() as db:
        return [dict(r._mapping) for r in db.execute(select(ai_calls)).all()]


def test_every_task_has_prompt_schema_and_fallback():
    assert set(gateway.TASKS) == set(TASK_SCHEMAS) == set(FALLBACKS)
    assert set(gateway.TASKS) <= set(prompts.available())
    assert all(gateway.TASKS[t][0][0] in ("gemini", "groq") for t in gateway.TASKS)


def test_primary_provider_success_and_call_log(monkeypatch):
    fake = FakeHTTP(monkeypatch, gemini=[TR])
    data, meta = gateway.run("translate_alert", "Translate: hello", Translation)
    assert data == TR and meta["provider"] == "gemini" and not meta["fallback_used"]
    assert fake.providers() == ["gemini"]
    assert fake.calls[0]["headers"]["x-goog-api-key"] == "test-gemini-key"
    assert "test-gemini-key" not in fake.calls[0]["url"]               # key never in the URL
    row = _calls()[-1]
    assert row["task"] == "translate_alert" and row["provider"] == "gemini" and row["ok"] is True
    assert set(row) == {"id", "task", "provider", "model", "latency_ms", "ok", "fallback_used", "cached",
                        "error_code", "created_at"}                     # never prompts or keys


def test_timeout_retries_once_then_falls_back_to_groq(monkeypatch):
    fake = FakeHTTP(monkeypatch, gemini=["timeout", "timeout"], groq=[TR])
    data, meta = gateway.run("translate_alert", "Translate: hello", Translation)
    assert data == TR and meta["provider"] == "groq" and meta["fallback_used"] is True
    assert fake.providers() == ["gemini", "gemini", "groq"]
    assert [c["error_code"] for c in _calls()][:2] == ["timeout", "timeout"]


def test_non_retryable_error_skips_retry(monkeypatch):
    fake = FakeHTTP(monkeypatch, gemini=[401], groq=[TR])
    data, _ = gateway.run("translate_alert", "x", Translation)
    assert data == TR and fake.providers() == ["gemini", "groq"]


def test_malformed_json_gets_one_repair_attempt(monkeypatch):
    fake = FakeHTTP(monkeypatch, gemini=["not json at all", TR])
    data, meta = gateway.run("translate_alert", "x", Translation)
    assert data == TR and meta["provider"] == "gemini"
    assert "Fix this JSON" in fake.prompt(1)


def test_schema_violation_after_repair_moves_to_next_provider(monkeypatch):
    fake = FakeHTTP(monkeypatch, gemini=[{"hi": "x"}, {"hi": "x"}], groq=[TR])
    data, meta = gateway.run("translate_alert", "x", Translation)
    assert data == TR and meta["provider"] == "groq"
    assert fake.providers() == ["gemini", "gemini", "groq"]


def test_all_providers_fail_returns_none(monkeypatch):
    FakeHTTP(monkeypatch, gemini=[503, 503], groq=[503, 503])
    data, meta = gateway.run("translate_alert", "x", Translation)
    assert data is None and meta["fallback_used"] and meta["provider"] == "fallback"
    assert _calls()[-1]["provider"] == "fallback"


def test_force_fail_flags_and_missing_keys_mean_unavailable(monkeypatch, keys):
    fake = FakeHTTP(monkeypatch, gemini=[TR], groq=[TR])
    monkeypatch.setattr(keys, "force_fail_gemini", True)
    monkeypatch.setattr(keys, "groq_api_key", "")
    data, meta = gateway.run("translate_alert", "x", Translation)
    assert data is None and fake.calls == [] and meta["error"] == "gemini_unavailable"
    assert gateway.status()["gemini"] == "unavailable"


def test_groq_never_receives_images(monkeypatch):
    fake = FakeHTTP(monkeypatch, gemini=[503, 503], groq=[{"label": "x", "confidence": 0.5}])
    data, _ = gateway.run("vision_label", "x", TASK_SCHEMAS["vision_label"], images=[(b"img", "image/jpeg")])
    assert data is None and "groq" not in fake.providers()


def test_cache_hit_skips_providers(monkeypatch):
    fake = FakeHTTP(monkeypatch, gemini=[TR])
    gateway.run("translate_alert", "same prompt", Translation)
    data, meta = gateway.run("translate_alert", "same prompt", Translation)
    assert data == TR and meta["cached"] is True and len(fake.calls) == 1


def test_demo_mode_replays_cache_with_providers_down(monkeypatch, keys):
    FakeHTTP(monkeypatch, gemini=[TR])
    gateway.run("translate_alert", "demo prompt", Translation)            # warm
    monkeypatch.setattr(keys, "demo_mode", True)
    monkeypatch.setattr(keys, "force_fail_gemini", True)
    monkeypatch.setattr(keys, "force_fail_groq", True)
    data, meta = gateway.run("translate_alert", "demo prompt", Translation)
    assert data == TR and meta["cached"]


def test_expired_cache_is_ignored_outside_demo_mode(monkeypatch, keys):
    fake = FakeHTTP(monkeypatch, gemini=[TR, {"hi": "b", "te": "b"}])
    monkeypatch.setattr(keys, "ai_cache_ttl_h", -1)                        # already expired
    gateway.run("translate_alert", "p", Translation)
    data, _ = gateway.run("translate_alert", "p", Translation)
    assert data == {"hi": "b", "te": "b"} and len(fake.calls) == 2


def test_prompts_are_pii_masked_before_sending(monkeypatch):
    fake = FakeHTTP(monkeypatch, gemini=[TR])
    gateway.run("translate_alert", "Call 98480 22338 or mail ravi@example.com", Translation)
    sent = fake.prompt(0)
    assert "98480" not in sent and "ravi@example.com" not in sent
    assert "[PHONE]" in sent and "[EMAIL]" in sent


def test_generate_renders_prompt_file_and_masks_variables(monkeypatch):
    fake = FakeHTTP(monkeypatch, gemini=[TR])
    data, meta = gateway.generate("translate_alert", {"text": "Alert for 9848022338", "glossary": {"NAQI": "NAQI"}},
                                  Translation)
    assert data == TR and not meta.get("deterministic")
    sent = fake.prompt(0)
    assert "Translate this public air-quality alert" in sent and "9848022338" not in sent


def test_generate_falls_back_deterministically_with_llms_off(monkeypatch, keys):
    monkeypatch.setattr(keys, "force_fail_gemini", True)
    monkeypatch.setattr(keys, "force_fail_groq", True)
    text = "Air quality is very poor. Avoid outdoor activity."
    data, meta = gateway.generate("translate_alert", {"text": text, "glossary": {}}, Translation)
    assert meta["deterministic"] and data["te"].startswith("గాలి నాణ్యత")
    hyps = [{"source": "traffic", "rank": 1, "contribution_low": 15, "contribution_high": 30, "strength": "medium",
             "evidence_for": ["ev_6"], "evidence_against": [], "missing": []}]
    data, _ = gateway.generate("explain_hypothesis", {"hypotheses": hyps, "evidence": []}, Explanations)
    t = data["explanations"][0]["text"]
    assert "Leading hypothesis" in t and "[ev_6]" in t and "caused by" not in t
    assert check_wording(t, [15, 30])["ok"]


@pytest.mark.parametrize("task", sorted(gateway.TASKS))
def test_every_task_runs_end_to_end_with_llms_off(monkeypatch, keys, task):
    monkeypatch.setattr(keys, "force_fail_gemini", True)
    monkeypatch.setattr(keys, "force_fail_groq", True)
    variables = {name: "x" for name in _placeholders(task)}
    data, meta = gateway.generate(task, variables, TASK_SCHEMAS[task])
    TASK_SCHEMAS[task].model_validate(data)
    assert meta["deterministic"]


def _placeholders(task):
    import string
    return {f for _, f, _, _ in string.Formatter().parse(prompts.load(task)) if f}


def test_wording_check_flags_dishonest_claims():
    bad = check_wording("PM2.5 was caused by traffic. It rose to 999 µg/m³. Source apportionment shows 40 %.", [40])
    reasons = {p["reason"] for p in bad["problems"]}
    assert not bad["ok"] and reasons == {"certainty", "unsupported_number", "apportionment"}
    assert check_wording("Evidence suggests traffic [ev_12] at 40 %.", [40])["ok"]
    assert not check_wording("Smoke from Acme Chemicals Ltd is probable.", [])["ok"]
