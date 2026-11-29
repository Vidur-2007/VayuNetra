"""Write-through persistence of incidents and investigations to B's tables (B6), and reload at startup.

The in-memory store stays the serving copy (fast SSE polling); every state change is written here so a restart
— or the integrated app — sees the same incidents, steps, evidence, hypotheses, portfolios, reports, alerts and
assignments. Each successful save calls shared.changed(), so other serverless instances reload (shared.reload).
Failures are logged and never break an API call. Works on SQLite (dev/tests) and Postgres (1001_intel.sql).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import delete, insert, select

from . import shared
from .config import get_settings
from .db import (agent_steps, alerts, assignments, evidence, hypotheses, incidents, investigations, portfolios,
                 reports, session_scope)
from .ports import parse_dt

log = logging.getLogger("vayunetra.intel.persist")


def _ts(s: str | None):
    return parse_dt(s) if s else None


def _iso(dt) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _iso_ms(dt) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _upsert(db, table, key: dict, values: dict) -> None:
    cond = [table.c[k] == v for k, v in key.items()]
    db.execute(delete(table).where(*cond))
    db.execute(insert(table).values(**key, **values))


def save_incident(inc: dict, event_ids: list[str] | None = None) -> None:
    try:
        with session_scope() as db:
            _upsert(db, incidents, {"id": inc["id"]}, {
                "kind": inc["kind"], "ward_id": inc["ward_id"], "lat": inc["lat"], "lng": inc["lng"],
                "pollutant": inc["pollutant"], "peak_value": inc["peak_value"], "detected_at": _ts(inc["detected_at"]),
                "status": inc["status"], "severity": inc["severity"], "is_replay": inc["is_replay"],
                "investigation_id": inc.get("investigation_id"), "summary": inc.get("summary"),
                "event_ids": list(event_ids or []), "updated_at": datetime.now(timezone.utc)})
    except Exception:
        log.warning("could not persist incident %s", inc.get("id"), exc_info=True)
        return
    shared.changed()


def _ev_row(inv_id: str, e: dict) -> dict:
    p = e["provenance"]
    u = p.get("uncertainty") or {}
    return {"investigation_id": inv_id, "id": e["id"], "kind": e["kind"], "summary": e["summary"],
            "value": e.get("value"), "unit": e.get("unit"), "supports": e.get("supports", []),
            "contradicts": e.get("contradicts", []), "lat": e.get("lat"), "lng": e.get("lng"),
            "origin": p["origin"], "provider": p["provider"], "is_simulated": p["is_simulated"],
            "observed_at": _ts(p.get("observed_at")), "generated_at": _ts(p.get("generated_at")),
            "resolution": p["resolution"], "averaging_period": p.get("averaging_period"),
            "quality_score": p.get("quality_score"), "unc_kind": u.get("kind"), "unc_low": u.get("low"),
            "unc_high": u.get("high"), "unc_level": u.get("level"), "unc_note": u.get("note"),
            "lineage": p.get("lineage"), "stale": p.get("stale")}


def _ev_doc(r) -> dict:
    p = {"origin": r.origin, "provider": r.provider, "is_simulated": r.is_simulated,
         "observed_at": _iso(r.observed_at), "generated_at": _iso(r.generated_at), "resolution": r.resolution,
         "averaging_period": r.averaging_period, "quality_score": r.quality_score, "lineage": r.lineage,
         "stale": r.stale}
    if r.unc_kind:
        p["uncertainty"] = {k: v for k, v in {"kind": r.unc_kind, "low": r.unc_low, "high": r.unc_high,
                                              "level": r.unc_level, "note": r.unc_note}.items() if v is not None}
    e = {"id": r.id, "kind": r.kind, "summary": r.summary, "value": r.value, "unit": r.unit,
         "supports": list(r.supports or []), "contradicts": list(r.contradicts or []), "lat": r.lat, "lng": r.lng,
         "provenance": {k: v for k, v in p.items() if v is not None}}
    return {k: v for k, v in e.items() if v is not None}


def save_investigation(inv: dict, extra: dict | None = None) -> None:
    """Investigation row + its evidence, hypotheses, portfolios and report (replacing earlier versions)."""
    extra = extra or {}
    try:
        with session_scope() as db:
            _upsert(db, investigations, {"id": inv["id"]}, {
                "incident_id": inv["incident_id"], "status": inv["status"], "thread_id": inv["id"],
                "forecast": inv.get("forecast"), "episode": inv.get("episode"),
                "verifier_loops": extra.get("loops", 0), "error": extra.get("error"),
                "started_at": _ts(inv["steps"][0]["at"]) if inv.get("steps") else datetime.now(timezone.utc),
                "finished_at": datetime.now(timezone.utc) if inv["status"] in ("finished", "failed") else None})
            db.execute(delete(evidence).where(evidence.c.investigation_id == inv["id"]))
            for e in inv.get("evidence") or []:
                db.execute(insert(evidence).values(**_ev_row(inv["id"], e)))
            db.execute(delete(hypotheses).where(hypotheses.c.investigation_id == inv["id"]))
            probs = extra.get("probs") or {}
            shap = extra.get("shap") or {}
            scores = extra.get("scores") or {}
            for h in inv.get("hypotheses") or []:
                db.execute(insert(hypotheses).values(
                    investigation_id=inv["id"], source=h["source"], rank=h["rank"],
                    contribution_low=h["contribution_low"], contribution_high=h["contribution_high"],
                    strength=h["strength"], evidence_for=h["evidence_for"], evidence_against=h["evidence_against"],
                    missing=h["missing"], explanation=h.get("explanation"),
                    classifier_prob=(extra.get("classifier") or {}).get(h["source"]),
                    evidence_score=scores.get(h["source"]), shap_top=shap.get(h["source"])))
            for p in inv.get("portfolios") or []:
                _upsert(db, portfolios, {"id": p["id"]}, {
                    "incident_id": p["incident_id"], "investigation_id": inv["id"], "budget_inr": p["budget_inr"],
                    "objective": p["objective"], "actions": p["actions"], "total_cost_inr": p["total_cost_inr"],
                    "scenario": p["scenario"], "method": p["method"], "greedy_comparison": p.get("greedy_comparison")})
            rep = inv.get("report")
            if rep:
                _upsert(db, reports, {"id": rep["id"]}, {
                    "incident_id": rep["incident_id"], "markdown": rep["markdown"], "citations": rep["citations"],
                    "alerts": rep["alerts"], "kind": "plan", "investigation_id": inv["id"]})
    except Exception:
        log.warning("could not persist investigation %s", inv.get("id"), exc_info=True)
        return
    shared.changed()


def save_assignments(incident_id: str, rows: list[dict], portfolio_id: str | None = None) -> None:
    try:
        with session_scope() as db:
            db.execute(delete(assignments).where(assignments.c.incident_id == incident_id))
            for a in rows:
                db.execute(insert(assignments).values(id=a["id"], incident_id=incident_id, portfolio_id=portfolio_id,
                                                      action_id=a["action_id"], department=a["department"],
                                                      deadline=_ts(a["deadline"]), status=a["status"]))
    except Exception:
        log.warning("could not persist assignments for %s", incident_id, exc_info=True)
        return
    shared.changed()


def save_alert(alert: dict) -> None:
    try:
        with session_scope() as db:
            _upsert(db, alerts, {"id": alert["id"]}, {
                "audience": alert["audience"], "ward_id": alert["ward_id"], "kind": alert["kind"],
                "severity": alert["severity"], "message": alert["message"], "created_at": _ts(alert["created_at"]),
                "incident_id": alert.get("incident_id")})
    except Exception:
        log.warning("could not persist alert %s", alert.get("id"), exc_info=True)
        return
    shared.changed()


def steps_after(investigation_id: str, after: int) -> tuple[list[dict], str | None]:
    """Serverless stream followers: the run's steps with seq > after, and its current status, from the database."""
    with session_scope() as db:
        rows = db.execute(select(agent_steps).where(agent_steps.c.investigation_id == investigation_id,
                                                    agent_steps.c.seq > after).order_by(agent_steps.c.seq)).all()
        status = db.execute(select(investigations.c.status).where(investigations.c.id == investigation_id)).scalar()
    return [_step_doc(r) for r in rows], status


def _step_doc(r) -> dict:
    s = {"seq": r.seq, "agent": r.agent, "kind": r.kind, "at": _iso_ms(r.at)}
    for k in ("tool", "input", "output", "ms", "ok"):
        if getattr(r, k) is not None:
            s[k] = getattr(r, k)
    return s


def load_all(store) -> int:
    """Merge persisted incidents/investigations into the store (DB wins over fixtures). Returns incidents loaded."""
    try:
        with session_scope() as db:
            inc_rows = db.execute(select(incidents)).all()
            inv_rows = db.execute(select(investigations)).all()
            ev_rows = db.execute(select(evidence)).all()
            hy_rows = db.execute(select(hypotheses).order_by(hypotheses.c.rank)).all()
            st_rows = db.execute(select(agent_steps).order_by(agent_steps.c.investigation_id, agent_steps.c.seq)).all()
            pf_rows = db.execute(select(portfolios)).all()
            rp_rows = db.execute(select(reports)).all()
            al_rows = db.execute(select(alerts)).all()
            as_rows = db.execute(select(assignments)).all()
    except Exception:
        log.warning("could not load persisted state", exc_info=True)
        return 0
    with store.lock:
        for r in inc_rows:
            d = {"id": r.id, "kind": r.kind, "ward_id": r.ward_id, "lat": r.lat, "lng": r.lng, "pollutant": r.pollutant,
                 "peak_value": r.peak_value, "detected_at": _iso(r.detected_at), "status": r.status,
                 "severity": r.severity, "is_replay": r.is_replay, "investigation_id": r.investigation_id,
                 "summary": r.summary}
            store.incidents[r.id] = {k: v for k, v in d.items() if v is not None}
            if r.event_ids:
                store.event_ids[r.id] = list(r.event_ids)        # dedupe keeps working after a restart
        for r in inv_rows:
            inv = {"id": r.id, "incident_id": r.incident_id, "status": r.status, "steps": [], "evidence": [],
                   "hypotheses": []}
            if r.forecast:
                inv["forecast"] = r.forecast
            if r.episode:
                inv["episode"] = r.episode
            store.investigations[r.id] = inv
        for r in st_rows:
            inv = store.investigations.get(r.investigation_id)
            if inv is not None:
                inv["steps"].append(_step_doc(r))
        for r in ev_rows:
            if r.investigation_id in store.investigations:
                store.investigations[r.investigation_id]["evidence"].append(_ev_doc(r))
        for r in hy_rows:
            inv = store.investigations.get(r.investigation_id)
            if inv is not None:
                h = {"source": r.source, "rank": r.rank, "contribution_low": r.contribution_low,
                     "contribution_high": r.contribution_high, "strength": r.strength,
                     "evidence_for": list(r.evidence_for or []), "evidence_against": list(r.evidence_against or []),
                     "missing": list(r.missing or [])}
                if r.explanation:
                    h["explanation"] = r.explanation
                inv["hypotheses"].append(h)
        for r in pf_rows:
            inv = store.investigations.get(r.investigation_id or "")
            if inv is not None:
                p = {"id": r.id, "incident_id": r.incident_id, "budget_inr": r.budget_inr, "objective": r.objective,
                     "actions": list(r.actions), "total_cost_inr": r.total_cost_inr, "scenario": r.scenario,
                     "method": r.method}
                if r.greedy_comparison:
                    p["greedy_comparison"] = r.greedy_comparison
                inv.setdefault("portfolios", []).append(p)
        for r in rp_rows:
            inv = store.investigations.get(r.investigation_id or "")
            if inv is not None:
                inv["report"] = {"id": r.id, "incident_id": r.incident_id, "markdown": r.markdown,
                                 "citations": r.citations, "alerts": r.alerts}
        known = {a["id"] for a in store.alerts}
        for r in al_rows:
            if r.id not in known:
                a = {"id": r.id, "audience": r.audience, "ward_id": r.ward_id, "kind": r.kind, "severity": r.severity,
                     "message": r.message, "created_at": _iso(r.created_at), "incident_id": r.incident_id}
                store.alerts.append({k: v for k, v in a.items() if v is not None})
        by_inc: dict[str, list[dict]] = {}
        for r in as_rows:
            by_inc.setdefault(r.incident_id, []).append(
                {"id": r.id, "incident_id": r.incident_id, "action_id": r.action_id, "department": r.department,
                 "deadline": _iso(r.deadline), "status": r.status})
        if by_inc:
            store.assignments = [a for a in store.assignments if a["incident_id"] not in by_inc] +                 [a for rows in by_inc.values() for a in rows]
        # an investigation that was running when the process stopped cannot resume its thread. Serverless: another
        # instance may be driving it right now, and a cut-off run resumes from its checkpoint (agents/runs.drive)
        if not get_settings().serverless:
            for inv in store.investigations.values():
                if inv["status"] == "running" and inv["id"] in {r.id for r in inv_rows}:
                    inv["status"] = "failed"
    return len(inc_rows)
