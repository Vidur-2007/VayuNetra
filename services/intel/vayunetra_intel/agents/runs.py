"""Run manager: starts/resumes LangGraph investigations, emits AgentSteps (store + agent_steps table + SSE),
and syncs node results into the incident/investigation the API serves.

Steps are appended in one place (`emit`) under a lock, so seq is gap-free even with parallel branches.
The investigation SSE endpoint follows the store, so a step appears on the stream only after it happened.
"""
from __future__ import annotations

import contextvars
import logging
import threading
import time
import traceback
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import insert

from .. import persist
from ..config import get_settings
from ..db import agent_steps, session_scope
from ..sse import intel_bus

log = logging.getLogger("vayunetra.intel.runs")
current_trace: "contextvars.ContextVar[str | None]" = contextvars.ContextVar("vayunetra_trace", default=None)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Run:
    def __init__(self, investigation_id: str, incident_id: str):
        self.investigation_id, self.incident_id = investigation_id, incident_id
        self.thread_id = investigation_id
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None

    def emit(self, agent: str, kind: str, tool: str | None = None, input: Any = None, output: Any = None,
             ms: float | None = None, ok: bool | None = None) -> dict:
        from ..store import store
        with self.lock, store.lock:
            inv = store.investigations[self.investigation_id]
            step = {"seq": len(inv["steps"]) + 1, "agent": agent, "kind": kind, "at": _now()}
            for k, v in (("tool", tool), ("input", input), ("output", output), ("ms", ms), ("ok", ok)):
                if v is not None:
                    step[k] = v
            inv["steps"].append(step)
        try:
            with session_scope() as db:
                db.execute(insert(agent_steps).values(investigation_id=self.investigation_id, seq=step["seq"],
                                                      agent=agent, kind=kind, tool=tool, input=input, output=output,
                                                      ms=ms, ok=ok, at=datetime.now(timezone.utc)))
        except Exception:
            log.warning("could not persist agent step %s/%s", self.investigation_id, step["seq"])
        from .. import tracing
        tracing.event(self.investigation_id, f"{agent}:{kind}",
                      {k: v for k, v in (("tool", tool), ("ms", ms), ("ok", ok)) if v is not None})
        delay = get_settings().agent_step_delay_s
        if delay > 0:
            time.sleep(delay)                # demo pacing only; never changes results
        return step


RUNS: dict[str, Run] = {}


def get_run(investigation_id: str) -> Run:
    return RUNS[investigation_id]


# ---------- applying graph results to the API state
_SYNC_KEYS = ("evidence", "hypotheses", "forecast", "episode", "portfolios", "report", "assignments")


def _sync(run: Run, values: dict) -> None:
    from ..store import store
    with store.lock:
        inv = store.investigations[run.investigation_id]
        if values.get("evidence") is not None:
            inv["evidence"] = values["evidence"]
        att = values.get("attribution") or {}
        if att.get("hypotheses") is not None:
            inv["hypotheses"] = att["hypotheses"]
        for k in ("forecast", "episode", "report"):
            if values.get(k):
                inv[k] = values[k]
        if values.get("portfolios"):
            inv["portfolios"] = values["portfolios"]
        if values.get("assignments"):
            store.graph_assignments[run.investigation_id] = values["assignments"]


def _finish(run: Run, values: dict, interrupted: bool) -> None:
    from ..store import store
    _sync(run, values)
    with store.lock:
        inv = store.investigations[run.investigation_id]
        inc = store.incidents.get(run.incident_id)
        val = values.get("validation") or {}
        if interrupted:
            inv["status"] = "awaiting_approval"
            if inc and inc["status"] in ("detected", "investigating"):
                inc["status"] = "awaiting_approval"
                hyps = inv.get("hypotheses") or []
                if hyps:
                    h = hyps[0]
                    from ..ai.fallbacks import SOURCE_LABEL
                    inc["summary"] = (f"Leading hypothesis: {SOURCE_LABEL.get(h['source'], h['source'])} "
                                      f"({h['contribution_low']:g}–{h['contribution_high']:g} %, {h['strength']} strength).")
        elif val.get("real_event") is False:
            inv["status"] = "finished"
            if inc:
                inc["status"] = "dismissed"
                inc["summary"] = f"Dismissed by sensor validation: {val.get('dismiss_reason')}"
        else:
            inv["status"] = "finished"
    if not interrupted:
        run.emit("supervisor", "run_finished", output={"status": inv["status"]})
    att = values.get("attribution") or {}
    persist.save_investigation(inv, {"probs": att.get("probs"), "shap": att.get("shap"), "scores": att.get("scores"),
                                     "classifier": att.get("classifier"), "loops": values.get("loop", 0)})
    if inc:
        persist.save_incident(inc, store.event_ids.get(inc["id"]))
        intel_bus.publish("incident_updated", dict(inc))


def _fail(run: Run, err: Exception) -> None:
    from ..store import store
    log.error("investigation %s failed: %s", run.investigation_id, traceback.format_exc())
    run.emit("supervisor", "run_failed", output={"error": type(err).__name__}, ok=False)
    with store.lock:
        inv = store.investigations[run.investigation_id]
        inv["status"] = "failed"
    persist.save_investigation(inv, {"error": type(err).__name__})


def _drive(run: Run, payload: Any) -> None:
    current_trace.set(run.investigation_id)
    from .graph import get_graph
    graph = get_graph()
    cfg = {"configurable": {"thread_id": run.thread_id}, "recursion_limit": 60}
    try:
        interrupted = False
        for chunk in graph.stream(payload, cfg, stream_mode="updates"):
            if "__interrupt__" in chunk:
                interrupted = True
                continue
            for update in chunk.values():
                if isinstance(update, dict):
                    _sync(run, {k: v for k, v in update.items() if k in _SYNC_KEYS or k == "attribution"})
        values = graph.get_state(cfg).values
        values = values if isinstance(values, dict) else values.model_dump()
        _finish(run, values, interrupted)
    except Exception as e:          # noqa: BLE001 — any failure becomes a run_failed step
        _fail(run, e)


def _launch(run: Run, payload: Any) -> None:
    if get_settings().run_inline:
        _drive(run, payload)
        return
    run.thread = threading.Thread(target=_drive, args=(run, payload), daemon=True,
                                  name=f"investigation-{run.investigation_id}")
    run.thread.start()


def start(incident: dict) -> str:
    """Create an investigation for the incident and run the graph until approval (or dismissal)."""
    from ..store import store
    inv_id = f"inv_{incident['id'].removeprefix('inc_')}_{uuid.uuid4().hex[:6]}"
    with store.lock:
        store.investigations[inv_id] = {"id": inv_id, "incident_id": incident["id"], "status": "running",
                                        "steps": [], "evidence": [], "hypotheses": []}
        real = store.incidents.get(incident["id"], incident)
        real["investigation_id"] = inv_id
        real["status"] = "investigating"
        snapshot = dict(real)
    run = Run(inv_id, incident["id"])
    RUNS[inv_id] = run
    persist.save_incident(snapshot, store.event_ids.get(incident["id"]))
    persist.save_investigation(store.investigations[inv_id])
    from .. import tracing
    tracing.trace(inv_id, "investigation", {"incident_id": incident["id"], "ward_id": incident["ward_id"],
                                            "pollutant": incident.get("pollutant"), "is_replay": incident.get("is_replay")})
    intel_bus.publish("incident_updated", snapshot)
    from .graph import initial_state
    _launch(run, initial_state(inv_id, incident))
    return inv_id


def resume(investigation_id: str, approval: dict) -> None:
    """Resume a run paused at human_approval with {portfolio_id, note}."""
    from langgraph.types import Command
    from ..store import store
    run = RUNS[investigation_id]
    with store.lock:
        store.investigations[investigation_id]["status"] = "running"
    _launch(run, Command(resume=approval))


def attach(investigation_id: str, incident_id: str) -> bool:
    """True when the investigation is a graph run that can be resumed: in this process, or (after a restart)
    from a persistent checkpoint paused at human_approval."""
    if investigation_id in RUNS:
        return True
    try:
        from .graph import get_graph
        snap = get_graph().get_state({"configurable": {"thread_id": investigation_id}})
    except Exception:          # noqa: BLE001
        return False
    if snap and snap.next == ("human_approval",):
        RUNS[investigation_id] = Run(investigation_id, incident_id)
        return True
    return False


def wait(investigation_id: str, timeout: float = 30.0) -> None:
    run = RUNS.get(investigation_id)
    if run and run.thread:
        run.thread.join(timeout)
