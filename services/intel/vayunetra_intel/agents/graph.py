"""Investigation graph (B4), exactly master §6.1:

supervisor → data_agent → sensor_validation ─(fault)→ END (incident dismissed with reason)
                                           └─(real)→ Send ×3 in parallel: weather_transport · source_attribution · forecast_agent
                                                     → mitigation_agent → verifier ─(insufficient, ≤ 2 loops)→ back to the 3 branches
                                                                                    └─(ok)→ human_approval (interrupt) → reporter → END

Engines compute every number; the LLM only writes the supervisor's plan and hypothesis explanations (and checks
wording), always through the gateway with deterministic fallbacks. State is plain JSON (checkpointable).
"""
from __future__ import annotations

import logging
from functools import lru_cache
from typing import Annotated, Any

from pydantic import BaseModel, Field

from .. import ports
from ..ai import gateway
from ..ai.fallbacks import Explanations, SupervisorPlan
from ..engines import attribution
from ..engines.evidence import build_context, fuse
from ..schemas import Evidence
from ..tools import call
from ..tools.weather import trajectory, wind_summary
from .runs import get_run

log = logging.getLogger("vayunetra.intel.graph")
MAX_LOOPS = 2
PARALLEL = ["weather_transport", "source_attribution", "forecast_agent"]


def merge_evidence(old: list[dict], new: list[dict]) -> list[dict]:
    """Reducer for parallel branches: union by evidence id, later versions replace earlier ones, order kept."""
    out = {e["id"]: e for e in (old or [])}
    for e in new or []:
        out[e["id"]] = e
    return list(out.values())


class InvestigationState(BaseModel):
    investigation_id: str
    incident: dict[str, Any]
    loop: int = 0
    plan: dict[str, Any] | None = None
    data: dict[str, Any] = Field(default_factory=dict)
    validation: dict[str, Any] | None = None
    evidence: Annotated[list[dict[str, Any]], merge_evidence] = Field(default_factory=list)
    transport: dict[str, Any] | None = None
    attribution: dict[str, Any] | None = None
    forecast: dict[str, Any] | None = None
    episode: dict[str, Any] | None = None
    portfolios: list[dict[str, Any]] = Field(default_factory=list)
    verifier: dict[str, Any] | None = None
    deterministic_text: bool = False
    approval: dict[str, Any] | None = None
    report: dict[str, Any] | None = None
    assignments: list[dict[str, Any]] = Field(default_factory=list)


def initial_state(investigation_id: str, incident: dict) -> dict:
    return {"investigation_id": investigation_id, "incident": dict(incident)}


def _ev(items: list[Evidence]) -> list[dict]:
    return [e.model_dump(mode="json", exclude_none=True) for e in items]


def _tool(state: InvestigationState, agent: str, name: str, **args):
    run = get_run(state.investigation_id)
    run.emit(agent, "tool_called", tool=name, input=args)
    out = call(name, **args)
    run.emit(agent, "tool_result", tool=name, output=out.summary(), ms=out.ms, ok=True)
    return out


def _scale(state: InvestigationState) -> float:
    """Each verifier loop widens the search (radius and window ×1.5)."""
    return 1.0 + 0.5 * state.loop


# ---------- nodes
def supervisor(state: InvestigationState) -> dict:
    run = get_run(state.investigation_id)
    inc = state.incident
    plan, meta = gateway.generate("supervisor_plan", {
        "incident": {k: inc.get(k) for k in ("id", "ward_id", "pollutant", "peak_value", "severity", "detected_at")},
        "completed": []}, SupervisorPlan)
    plan = {"next": plan["next"], "reason": plan["reason"], "llm": not meta.get("deterministic")}
    run.emit("supervisor", "step_started", input={"incident_id": inc["id"]}, output=plan)
    return {"plan": plan}


def data_agent(state: InvestigationState) -> dict:
    run = get_run(state.investigation_id)
    inc = state.incident
    lat, lng = inc["lat"], inc["lng"]
    run.emit("data_agent", "step_started")
    local = _tool(state, "data_agent", "get_readings", lat=lat, lng=lng, radius_km=5, hours=24)
    regional = _tool(state, "data_agent", "get_readings", lat=lat, lng=lng, radius_km=15, hours=24)
    weather = _tool(state, "data_agent", "get_weather", lat=lat, lng=lng)
    wind = _tool(state, "data_agent", "get_wind", lat=lat, lng=lng, hours=12)
    wind_from = wind.data["mean_dir_deg"]
    fires = _tool(state, "data_agent", "get_fires", lat=lat, lng=lng, radius_km=25, hours=24, wind_from_deg=wind_from)
    data = {"local": local.summary(), "regional": regional.summary(), "weather": weather.summary(),
            "wind": {k: v for k, v in wind.data.items() if not k.startswith("_")}, "fires": fires.data,
            "clock": ports.replay_clock().strftime("%Y-%m-%dT%H:%M:%SZ")}
    return {"data": data, "evidence": _ev(wind.evidence + fires.evidence)}


def sensor_validation(state: InvestigationState) -> dict:
    run = get_run(state.investigation_id)
    inc = state.incident
    run.emit("sensor_validation", "step_started")
    out = _tool(state, "sensor_validation", "get_station_health", lat=inc["lat"], lng=inc["lng"],
                station_ids=list(inc.get("station_ids") or []) or state.data["local"].get("stations", [])[:2],
                pollutant=inc.get("pollutant", "pm25") if inc.get("pollutant") in ("pm25", "pm10") else "pm25")
    v = {"real_event": out.data["real_event"], "dismiss_reason": out.data["dismiss_reason"],
         "healthy_rose": out.data["healthy_rose"], "reference_rose": out.data["reference_rose"]}
    run.emit("sensor_validation", "finding", output={**v, "evidence": [e.id for e in out.evidence]})
    return {"validation": v, "evidence": _ev(out.evidence)}


def route_after_validation(state: InvestigationState):
    from langgraph.graph import END
    from langgraph.types import Send
    if not (state.validation or {}).get("real_event"):
        return END
    return [Send(n, state) for n in PARALLEL]


def weather_transport(state: InvestigationState) -> dict:
    run = get_run(state.investigation_id)
    inc = state.incident
    run.emit("weather_transport", "step_started", input={"loop": state.loop})
    hours = min(12, int(6 * _scale(state)))
    out = _tool(state, "weather_transport", "back_trajectory", lat=inc["lat"], lng=inc["lng"], hours=hours)
    w = state.data.get("wind") or {}
    t = {"max_distance_km": out.data["max_distance_km"], "local": out.data["local"], "hours": hours,
         "origin_bearing_deg": out.data.get("origin_bearing_deg"), "calm_hours": w.get("calm_hours"),
         "min_blh_m": w.get("min_blh_m")}
    run.emit("weather_transport", "finding", output={**t, "evidence": [e.id for e in out.evidence]})
    return {"transport": t, "evidence": _ev(out.evidence)}


def source_attribution(state: InvestigationState) -> dict:
    run = get_run(state.investigation_id)
    inc = state.incident
    lat, lng = inc["lat"], inc["lng"]
    s = _scale(state)
    run.emit("source_attribution", "step_started", input={"loop": state.loop})
    wind = state.data.get("wind") or {}
    wind_from = wind.get("mean_dir_deg")
    feats = _tool(state, "source_attribution", "nearby_features", lat=lat, lng=lng, radius_km=round(3 * s, 1),
                  kinds=["construction", "industrial", "roads_major"], wind_from_deg=wind_from)
    traffic = _tool(state, "source_attribution", "traffic_load", lat=lat, lng=lng,
                    roads_major=feats.data["counts"].get("roads_major"))
    cit = _tool(state, "source_attribution", "citizen_reports_near", lat=lat, lng=lng, radius_km=round(2 * s, 1),
                hours=int(2 * s))
    # the trajectory is recomputed from the same winds (deterministic) so this branch does not wait for weather_transport
    hist = ports.wind_history(lat, lng, min(12, int(6 * s)))
    traj = trajectory(lat, lng, hist)
    traj["local"] = traj["max_distance_km"] <= 20
    ctx = build_context(
        clock=state.data["clock"], local=state.data["local"], regional=state.data["regional"],
        wind={**wind_summary(hist), **{k: wind.get(k) for k in ("rh",) if wind.get(k) is not None}},
        trajectory=traj, features=feats.data, fires=state.data["fires"], traffic=traffic.data, citizen=cit.data,
        inputs={"readings": "ev_neighbour", "wind": "ev_wind", "trajectory": "ev_trajectory", "fires": "ev_fire",
                "traffic": "ev_traffic", "features": next((e.id for e in feats.evidence), None),
                "regional": "ev_neighbour", "origins": state.data["local"].get("origins", [])})
    fu = fuse(ctx, cit.evidence)
    ranked = attribution.rank(fu)
    hyps = ranked["hypotheses"]
    evidence = _ev(feats.evidence + traffic.evidence + cit.evidence) + _ev([e for e in fu.evidence
                                                                           if not e.id.startswith("ev_citizen")])
    hyps, explain_key = _explain(hyps, evidence, deterministic=state.deterministic_text)
    run.emit("source_attribution", "hypothesis_ranked", output={
        "leading": hyps[0]["source"] if hyps else None, "ranked": [h["source"] for h in hyps],
        "probabilities": {h["source"]: ranked["probs"][h["source"]] for h in hyps},
        "shap_top": ranked["shap"].get(hyps[0]["source"], []) if hyps else []})
    return {"attribution": {"hypotheses": hyps, "probs": ranked["probs"], "classifier": ranked["classifier"],
                            "shap": ranked["shap"], "scores": fu.scores, "explain_cache_key": explain_key},
            "evidence": evidence}


def _explain(hyps: list[dict], evidence: list[dict], deterministic: bool) -> tuple[list[dict], str | None]:
    from ..ai.fallbacks import FALLBACKS
    slim_h = [{k: h[k] for k in ("source", "rank", "contribution_low", "contribution_high", "strength",
                                  "evidence_for", "evidence_against")} for h in hyps]
    slim_e = [{k: e.get(k) for k in ("id", "kind", "summary", "value", "unit")} for e in evidence]
    key = None
    if deterministic:
        out = FALLBACKS["explain_hypothesis"]({"hypotheses": slim_h})
    else:
        out, meta = gateway.generate("explain_hypothesis", {"hypotheses": slim_h, "evidence": slim_e}, Explanations)
        key = None if meta.get("deterministic") else meta.get("cache_key")
    text = {x["source"]: x["text"] for x in out["explanations"]}
    return [{**h, "explanation": text.get(h["source"]) or
             FALLBACKS["explain_hypothesis"]({"hypotheses": [h]})["explanations"][0]["text"]} for h in hyps], key


def forecast_agent(state: InvestigationState) -> dict:
    run = get_run(state.investigation_id)
    inc = state.incident
    run.emit("forecast_agent", "step_started")
    pol = inc.get("pollutant") if inc.get("pollutant") in ("pm25", "pm10") else "pm25"
    f = _tool(state, "forecast_agent", "forecast", kind="ward", id=inc["ward_id"], pollutant=pol)
    e = _tool(state, "forecast_agent", "episode_risk", ward_id=inc["ward_id"])
    return {"forecast": f.data["forecast"], "episode": e.data["episode"]}


def mitigation_agent(state: InvestigationState) -> dict:
    import time
    from .mitigation import DEFAULT_BUDGETS, DEFAULT_MAX_LEAD_H, build_portfolio
    run = get_run(state.investigation_id)
    run.emit("mitigation_agent", "step_started")
    inv = {"hypotheses": (state.attribution or {}).get("hypotheses") or [], "forecast": state.forecast}
    pfs: list[dict] = []
    for budget in DEFAULT_BUDGETS:
        args = {"budget_inr": budget, "max_lead_time_h": DEFAULT_MAX_LEAD_H, "objective": "reduction"}
        run.emit("mitigation_agent", "tool_called", tool="optimise", input=args)
        t0 = time.perf_counter()
        pf = build_portfolio(state.incident, inv, budget, DEFAULT_MAX_LEAD_H)
        ms = round((time.perf_counter() - t0) * 1000, 1)
        run.emit("mitigation_agent", "tool_result", tool="optimise", ms=ms, ok=pf is not None, output=(
            {"portfolio_id": pf["id"], "actions": pf["actions"], "total_cost_inr": pf["total_cost_inr"],
             "immediate": pf["scenario"]["immediate"], "method": pf["method"]} if pf else {"portfolio_id": None}))
        if pf and all(pf["actions"] != p["actions"] for p in pfs):
            pfs.append(pf)
    run.emit("mitigation_agent", "finding", output={"portfolios": [p["id"] for p in pfs]})
    return {"portfolios": pfs}


def verifier(state: InvestigationState) -> dict:
    """B10: reject weakly supported hypotheses, check numbers and wording, loop back (≤ 2) when insufficient."""
    run = get_run(state.investigation_id)
    run.emit("verifier", "step_started", input={"loop": state.loop})
    from .mitigation import DEFAULT_BUDGETS, DEFAULT_MAX_LEAD_H, build_portfolio
    from .verify import verify
    decision = verify(state.model_dump())
    loop_back = not decision["sufficient"] and state.loop < MAX_LOOPS
    if loop_back:
        action = "loop"
    elif decision["ok"]:
        action = "accept"
    elif decision["hypotheses"]:
        action = "accept_after_rejections" if not decision["text_problems"] else "accept_with_fallback"
    else:
        action = "no_hypothesis_met_the_evidence_bar"
    kept = decision.pop("hypotheses")
    decision.update(loop=state.loop, action=action)
    run.emit("verifier", "verifier_decision", output=decision)
    upd: dict = {"verifier": decision}
    if decision["text_problems"]:
        gateway.invalidate((state.attribution or {}).get("explain_cache_key"))      # never replay rejected text
    if loop_back:
        upd.update(loop=state.loop + 1, deterministic_text=state.deterministic_text or decision["text_problems"] > 0)
        return upd
    original = (state.attribution or {}).get("hypotheses", [])
    reranked = [h["source"] for h in kept] != [h["source"] for h in original]
    if decision["text_problems"] or reranked:
        kept, _ = _explain(kept, state.evidence, deterministic=True)
    upd["attribution"] = {**(state.attribution or {}), "hypotheses": kept, "rejected": decision["rejected"]}
    if reranked:
        # portfolios must rest on verified hypotheses only
        inv = {"hypotheses": kept, "forecast": state.forecast}
        pfs = []
        for budget in DEFAULT_BUDGETS:
            pf = build_portfolio(state.incident, inv, budget, DEFAULT_MAX_LEAD_H) if kept else None
            if pf and all(pf["actions"] != p["actions"] for p in pfs):
                pfs.append(pf)
        upd["portfolios"] = pfs
        run.emit("verifier", "finding", output={"replanned_portfolios": [p["id"] for p in pfs],
                                                "on_hypotheses": [h["source"] for h in kept]})
    return upd


def route_after_verifier(state: InvestigationState):
    from langgraph.types import Send
    if (state.verifier or {}).get("action") == "loop":
        return [Send(n, state) for n in PARALLEL]
    return "human_approval"


def human_approval(state: InvestigationState) -> dict:
    from langgraph.types import interrupt
    run = get_run(state.investigation_id)
    run.emit("human_approval", "awaiting_approval", output={"portfolios": [p["id"] for p in state.portfolios]})
    decision = interrupt({"investigation_id": state.investigation_id, "portfolios": [p["id"] for p in state.portfolios]})
    run.emit("human_approval", "finding", output={"approved_portfolio": decision.get("portfolio_id"),
                                                  "note": decision.get("note")})
    return {"approval": decision}


def reporter(state: InvestigationState) -> dict:
    run = get_run(state.investigation_id)
    run.emit("reporter", "step_started")
    from .report import build_report
    out = build_report(state.model_dump(), lambda name, **a: _tool(state, "reporter", name, **a))
    run.emit("reporter", "report_ready", output={"report_id": out["report"]["id"], **out["meta"],
                                                 "assignments": [a["id"] for a in out["assignments"]]})
    return {"report": out["report"], "assignments": out["assignments"]}


# ---------- graph
def build(checkpointer=None):
    from langgraph.graph import END, START, StateGraph
    g = StateGraph(InvestigationState)
    for name, fn in (("supervisor", supervisor), ("data_agent", data_agent), ("sensor_validation", sensor_validation),
                     ("weather_transport", weather_transport), ("source_attribution", source_attribution),
                     ("forecast_agent", forecast_agent), ("mitigation_agent", mitigation_agent), ("verifier", verifier),
                     ("human_approval", human_approval), ("reporter", reporter)):
        g.add_node(name, fn)
    g.add_edge(START, "supervisor")
    g.add_edge("supervisor", "data_agent")
    g.add_edge("data_agent", "sensor_validation")
    g.add_conditional_edges("sensor_validation", route_after_validation, [*PARALLEL, END])
    g.add_edge(PARALLEL, "mitigation_agent")                       # join: waits for all three branches
    g.add_edge("mitigation_agent", "verifier")
    g.add_conditional_edges("verifier", route_after_verifier, [*PARALLEL, "human_approval"])
    g.add_edge("human_approval", "reporter")
    g.add_edge("reporter", END)
    return g.compile(checkpointer=checkpointer)


def _checkpointer():
    from ..config import get_settings
    url = get_settings().database_url
    if url.startswith(("postgres://", "postgresql")):
        try:
            from langgraph.checkpoint.postgres import PostgresSaver
            from psycopg import Connection
            libpq = url.replace("postgresql+psycopg://", "postgresql://")
            if get_settings().serverless:
                # instances are frozen between requests and their connections go stale: a small pool that checks
                # each connection before use; no prepared statements (Supabase transaction pooler)
                from psycopg_pool import ConnectionPool
                pool = ConnectionPool(libpq, min_size=0, max_size=2, open=True, check=ConnectionPool.check_connection,
                                      kwargs={"autocommit": True, "prepare_threshold": None})
                saver = PostgresSaver(pool)
            else:
                conn = Connection.connect(libpq, autocommit=True, prepare_threshold=0)
                saver = PostgresSaver(conn)
            saver.setup()
            return saver
        except Exception as e:          # noqa: BLE001
            log.warning("Postgres checkpointer unavailable (%s); using in-memory checkpoints", type(e).__name__)
    from langgraph.checkpoint.memory import InMemorySaver
    return InMemorySaver()


@lru_cache
def get_graph():
    return build(_checkpointer())
