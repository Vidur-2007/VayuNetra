"""B4 LangGraph investigation: topology, parallel branches, verifier loop, interrupt/resume, dismissal, persistence."""
import json

import httpx
import pytest
from sqlalchemy import select

from vayunetra_intel import schemas as S
from vayunetra_intel.agents import graph as G
from vayunetra_intel.agents import runs
from vayunetra_intel.config import get_settings
from vayunetra_intel.db import agent_steps, session_scope
from vayunetra_intel.store import store

EVENT = {"id": "evt_graph", "ward_id": "kukatpally", "lat": 17.4849, "lng": 78.4138, "pollutant": "pm25",
         "value": 224.0, "baseline": 61.0, "z": 6.8, "detected_at": "2026-02-02T16:30:00Z",
         "station_ids": ["ls_kukatpally_01", "sanathnagar_tspcb"], "severity": "severe", "is_replay": True}


def _inject(client, **over):
    r = client.post("/api/intel/dev/inject-event", json={**EVENT, **over})
    assert r.status_code == 200, r.text
    inc = r.json()
    return inc, store.investigations[inc["investigation_id"]]


def test_graph_topology_matches_master_6_1():
    g = G.build().get_graph()
    nodes = set(g.nodes) - {"__start__", "__end__"}
    assert nodes == {"supervisor", "data_agent", "sensor_validation", "weather_transport", "source_attribution",
                     "forecast_agent", "mitigation_agent", "verifier", "human_approval", "reporter"}


def test_injected_event_runs_to_awaiting_approval(client):
    inc, inv = _inject(client)
    assert inc["status"] == "awaiting_approval" and inv["status"] == "awaiting_approval"
    steps = [S.AgentStep.model_validate(s) for s in inv["steps"]]
    assert [s.seq for s in steps] == list(range(1, len(steps) + 1))
    order = [s.agent for s in steps if s.kind == "step_started"]
    assert order[:3] == ["supervisor", "data_agent", "sensor_validation"]
    assert set(order[3:6]) == set(G.PARALLEL)                       # parallel branches start together
    assert order[6:] == ["mitigation_agent", "verifier"]
    assert steps[-1].kind == "awaiting_approval" and steps[-1].agent == "human_approval"
    kinds = [s.kind for s in steps]
    assert kinds.index("hypothesis_ranked") < kinds.index("verifier_decision") < kinds.index("awaiting_approval")
    for s in steps:
        json.dumps(s.input), json.dumps(s.output)
        if s.kind == "tool_result":
            assert s.ms is not None and s.ok is True


def test_hypotheses_and_evidence_follow_the_rules(client):
    _, inv = _inject(client)
    full = S.Investigation.model_validate(client.get(f"/api/investigations/{inv['id']}").json())
    ids = {e.id for e in full.evidence}
    assert full.hypotheses and full.hypotheses[0].source == "other"
    for e in full.evidence:
        assert e.provenance.provider and e.provenance.generated_at
    for h in full.hypotheses:
        assert h.contribution_low < h.contribution_high and h.strength and h.missing
        assert h.evidence_for and set(h.evidence_for) <= ids and set(h.evidence_against) <= ids
        text = h.explanation.lower()
        assert ("leading hypothesis" in text or "probable" in text) and "caused by" not in text
    assert full.forecast and full.episode
    kinds = {e.kind for e in full.evidence}
    assert {"wind", "fire", "trajectory", "neighbour_station", "pollutant_ratio", "timing", "land_use",
            "traffic"} <= kinds


def test_faulty_sensor_event_is_dismissed(client):
    inc, inv = _inject(client, id="evt_fault", ward_id="sanathnagar", lat=17.4590, lng=78.4340,
                       station_ids=["ls_sanathnagar_03"], value=41.0)
    assert inc["status"] == "dismissed" and "flatline" in inc["summary"]
    assert inv["status"] == "finished" and not inv["hypotheses"]
    agents = {s["agent"] for s in inv["steps"]}
    assert "source_attribution" not in agents and inv["steps"][-1]["kind"] == "run_finished"


def test_steps_are_persisted(client):
    _, inv = _inject(client, id="evt_persist", detected_at="2026-03-01T10:00:00Z")
    with session_scope() as db:
        rows = db.execute(select(agent_steps.c.seq).where(agent_steps.c.investigation_id == inv["id"])).all()
    assert len(rows) == len(inv["steps"])


def test_checkpointed_run_resumes_after_approval(client):
    _, inv = _inject(client, id="evt_resume", detected_at="2026-03-02T10:00:00Z")
    cfg = {"configurable": {"thread_id": inv["id"]}}
    snap = G.get_graph().get_state(cfg)
    assert snap.next == ("human_approval",)                            # paused at the interrupt
    runs.resume(inv["id"], {"portfolio_id": "none", "note": "test"})
    assert inv["status"] == "finished" and inv["report"]["alerts"]["te"]
    assert [s["kind"] for s in inv["steps"][-3:]] == ["step_started", "report_ready", "run_finished"] or \
        inv["steps"][-1]["kind"] == "run_finished"


class _LLM:
    """Gemini answers every task; explain_hypothesis invents a number the first time."""

    def __init__(self, monkeypatch):
        self.n_explain = 0
        monkeypatch.setattr(httpx, "post", self.post)

    def post(self, url, json=None, headers=None, timeout=None, **kw):
        prompt = json["contents"][0]["parts"][0]["text"] if "contents" in json else json["messages"][1]["content"]
        if "explain ranked probable pollution sources" in prompt:
            self.n_explain += 1
            text = {"explanations": [{"source": "other", "text": "Leading hypothesis: fireworks, probable at 97 % [ev_sig_ratio]."}]}
        elif "supervisor" in prompt:
            text = {"next": ["data_agent"], "reason": "Start with the data."}
        else:
            text = {"ok": True, "problems": []}
        body = __import__("json").dumps(text)
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"candidates": [{"content": {"parts": [{"text": body}]}}]})


def test_verifier_loops_on_invented_number_then_uses_deterministic_text(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "gemini_api_key", "k")
    monkeypatch.setattr(s, "groq_api_key", "")
    llm = _LLM(monkeypatch)
    _, inv = _inject(client, id="evt_loop", detected_at="2026-03-03T10:00:00Z")
    decisions = [st["output"] for st in inv["steps"] if st["kind"] == "verifier_decision"]
    assert decisions[0]["action"] == "loop" and any(p["reason"] == "unsupported_number" for p in decisions[0]["problems"])
    assert decisions[-1]["sufficient"] is True and len(decisions) == 2
    assert llm.n_explain == 1                       # the loop re-ran with deterministic wording
    from sqlalchemy import select as _select
    from vayunetra_intel.db import ai_cache, session_scope as _scope
    with _scope() as db:                            # the rejected LLM text is no longer cached
        tasks = [r.task for r in db.execute(_select(ai_cache.c.task)).all()]
    assert "explain_hypothesis" not in tasks
    assert "97" not in inv["hypotheses"][0]["explanation"]
    plan = inv["steps"][0]["output"]
    assert plan["llm"] is True


def test_run_failure_becomes_run_failed_step(client, monkeypatch):
    monkeypatch.setattr(G, "forecast_agent", None)
    def boom(state):
        raise RuntimeError("forecast engine down")
    G.get_graph.cache_clear()
    monkeypatch.setattr(G, "forecast_agent", boom)
    try:
        _, inv = _inject(client, id="evt_fail", detected_at="2026-03-04T10:00:00Z")
        assert inv["status"] == "failed" and inv["steps"][-1]["kind"] == "run_failed"
    finally:
        G.get_graph.cache_clear()
