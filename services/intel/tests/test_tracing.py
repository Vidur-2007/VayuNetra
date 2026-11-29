"""B20 Langfuse tracing: off by default; when on, metadata-only events go to the ingestion API, PII-masked text
only with capture_io."""
import base64

import httpx
import pytest

from vayunetra_intel import tracing
from vayunetra_intel.config import get_settings

EVENT = {"id": "evt_b20", "ward_id": "kukatpally", "lat": 17.4849, "lng": 78.4138, "pollutant": "pm25",
         "value": 224.0, "baseline": 61.0, "z": 6.8, "detected_at": "2026-11-15T16:30:00Z",
         "station_ids": ["ls_kukatpally_01", "sanathnagar_tspcb"], "severity": "severe", "is_replay": True}


class Ingest:
    def __init__(self, monkeypatch):
        self.batches = []
        monkeypatch.setattr(httpx, "post", self.post)

    def post(self, url, json=None, auth=None, timeout=None, **kw):
        assert url == "https://lf.example/api/public/ingestion" and auth == ("pk-lf-1", "sk-lf-1")
        self.batches.append(json["batch"])
        return httpx.Response(207, request=httpx.Request("POST", url), json={"successes": [], "errors": []})

    def events(self):
        return [e for b in self.batches for e in b]


@pytest.fixture
def on(monkeypatch):
    s = get_settings()
    for k, v in (("langfuse_enabled", True), ("langfuse_public_key", "pk-lf-1"), ("langfuse_secret_key", "sk-lf-1"),
                 ("langfuse_host", "https://lf.example"), ("langfuse_capture_io", False)):
        monkeypatch.setattr(s, k, v)
    monkeypatch.setattr(tracing, "_ensure_worker", lambda: None)          # flush synchronously in tests
    tracing.flush()
    return s


def test_off_by_default_sends_nothing(client, monkeypatch):
    sent = []
    monkeypatch.setattr(httpx, "post", lambda *a, **k: sent.append(a))
    assert not tracing.enabled()
    tracing.trace("t", "x")
    assert tracing.flush() == 0 and sent == []


def test_investigation_trace_steps_and_llm_calls(client, on, monkeypatch):
    ing = Ingest(monkeypatch)
    inc = client.post("/api/intel/dev/inject-event", json=EVENT).json()
    assert tracing.flush() > 0
    ev = ing.events()
    traces = [e for e in ev if e["type"] == "trace-create"]
    steps = [e for e in ev if e["type"] == "event-create"]
    gens = [e for e in ev if e["type"] == "generation-create"]
    assert traces[0]["body"]["id"] == inc["investigation_id"]
    assert any(s["body"]["name"] == "human_approval:awaiting_approval" for s in steps)
    assert all(s["body"]["traceId"] == inc["investigation_id"] for s in steps)
    assert gens and all("input" not in g["body"] and "output" not in g["body"] for g in gens)    # metadata only
    assert {"provider", "latency_ms", "ok", "fallback_used"} <= set(gens[0]["body"]["metadata"])


def test_capture_io_masks_pii(on, monkeypatch):
    monkeypatch.setattr(on, "langfuse_capture_io", True)
    ing = Ingest(monkeypatch)
    tracing.generation("translate_alert", "gemini", "m", 12, True, False, False, prompt="call 9848022338",
                       output={"te": "mail a@b.co"})
    tracing.flush()
    g = ing.events()[0]["body"]
    assert g["input"] == "call [PHONE]" and g["output"] == {"te": "mail [EMAIL]"}


def test_ingestion_failure_never_raises(on, monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(httpx, "post", boom)
    tracing.event("t", "x")
    assert tracing.flush() == 0
