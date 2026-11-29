"""Part B Intelligence API (master §8.2): `router = APIRouter(prefix='/api')`.

B-P0: every endpoint answers from fixtures through the in-memory stub store (store.py); responses are validated
against the §7 models on the way out, so fixture drift fails loudly. Later tasks swap the store calls for the
LangGraph run, engines and Postgres without changing these signatures.
"""
from __future__ import annotations

import asyncio
import uuid
from typing import Any, AsyncIterator

from fastapi import APIRouter, File, Form, Header, Query, Request, Response, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

from . import schemas as S
from .ai import gateway
from .ai.fallbacks import Translation
from .config import get_settings
from .errors import err, not_found
from .intake import on_pollution_event
from .sse import HEARTBEAT, SSE_HEADERS, format_event, intel_bus
from .store import OPEN_STATUSES, now_iso, store

router = APIRouter(prefix="/api", tags=["intel"])
AUTHORITY_HEADER = "X-VayuNetra-Role"


def out(model: type[BaseModel] | None, data: Any, status: int = 200) -> JSONResponse:
    """Validate against the contract model, then serialise with unset optionals omitted."""
    if model is not None:
        data = [model.model_validate(d) for d in data] if isinstance(data, list) else model.model_validate(data)
    return JSONResponse(S.dump(data), status_code=status)


def _incident(inc_id: str) -> dict:
    inc = store.incident(inc_id)
    if inc is None:
        raise not_found("incident", inc_id)
    return inc


def _sse(gen: AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(gen, media_type="text/event-stream", headers=SSE_HEADERS)


# ---------- incidents
@router.get("/incidents")
def list_incidents(status: S.IncidentStatus | None = None):
    return out(S.Incident, store.list_incidents(status))


@router.get("/incidents/{incident_id}")
def get_incident(incident_id: str):
    inc = _incident(incident_id)
    data = dict(inc)
    inv = store.investigation(inc["investigation_id"]) if inc.get("investigation_id") else None
    if inv:
        data["investigation"] = inv
    return out(S.IncidentDetail, data)


@router.post("/incidents/{incident_id}/investigate")
def investigate(incident_id: str):
    inc = _incident(incident_id)
    inv = store.investigation(inc["investigation_id"]) if inc.get("investigation_id") else None
    if inv and inv["status"] in ("running", "awaiting_approval"):
        return {"investigation_id": inv["id"]}
    return {"investigation_id": store.start_run(inc)}


@router.post("/incidents/{incident_id}/approve")
def approve(incident_id: str, body: S.ApproveRequest):
    inc = _incident(incident_id)
    inv = store.investigation(inc.get("investigation_id") or "")
    if inv is None or inv["status"] != "awaiting_approval":
        raise err(409, "not_awaiting_approval", "This investigation is not waiting for approval",
                  {"status": inv["status"] if inv else None})
    if body.portfolio_id not in {p["id"] for p in inv.get("portfolios") or []}:
        raise not_found("portfolio", body.portfolio_id)
    return out(S.Investigation, store.approve(inc, body.portfolio_id, body.note))


@router.post("/incidents/{incident_id}/dismiss")
def dismiss(incident_id: str, body: S.DismissRequest):
    inc = _incident(incident_id)
    if inc["status"] == "closed":
        raise err(409, "already_closed", "A closed incident cannot be dismissed")
    return out(S.Incident, store.set_status(inc, "dismissed", f"Dismissed: {body.reason}"))


@router.post("/incidents/{incident_id}/assign")
def assign(incident_id: str, body: S.AssignRequest):
    inc = _incident(incident_id)
    if inc["status"] not in OPEN_STATUSES:
        raise err(409, "incident_not_open", f"Incident is {inc['status']}")
    pf = next((p for p in store.portfolios_for(inc) if p["id"] == body.portfolio_id), None)
    if pf is None:
        raise not_found("portfolio", body.portfolio_id)
    return out(S.Assignment, store.assign(inc, pf))


@router.post("/incidents/{incident_id}/close")
def close(incident_id: str):
    inc = _incident(incident_id)
    if inc["status"] == "dismissed":
        raise err(409, "already_dismissed", "A dismissed incident cannot be closed")
    return out(S.Incident, store.set_status(inc, "closed"))


@router.post("/incidents/{incident_id}/reopen")
def reopen(incident_id: str):
    """Additive (C): reopen a closed or dismissed incident at the stage its work had reached."""
    inc = _incident(incident_id)
    if inc["status"] not in ("closed", "dismissed"):
        raise err(409, "not_closed", f"Only closed or dismissed incidents can be reopened (is {inc['status']})")
    inv = store.investigation(inc.get("investigation_id") or "") or {}
    if store.verifications.get(incident_id):
        status = "verifying"
    elif any(a["incident_id"] == incident_id for a in store.assignments):
        status = "action_assigned"
    elif inv.get("status") == "awaiting_approval":
        status = "awaiting_approval"
    else:
        status = "detected"
    inc.pop("summary", None) if (inc.get("summary") or "").startswith("Dismissed") else None
    return out(S.Incident, store.set_status(inc, status))


# 1. assignments of an incident
@router.get("/incidents/{incident_id}/assignments")
def incident_assignments(incident_id: str):
    """Additive (C): the incident's assignments with departments and deadlines."""
    _incident(incident_id)
    rows = [a for a in store.assignments if a["incident_id"] == incident_id]
    return out(S.Assignment, sorted(rows, key=lambda a: a["deadline"]))


# ---------- investigations
@router.get("/investigations/{investigation_id}")
def get_investigation(investigation_id: str):
    inv = store.investigation(investigation_id)
    if inv is None:
        raise not_found("investigation", investigation_id)
    return out(S.Investigation, inv)


@router.get("/investigations/{investigation_id}/stream")
async def stream_investigation(investigation_id: str, request: Request, after: int = Query(0, ge=0),
                               follow: bool = True, last_event_id: str | None = Header(None)):
    """SSE of AgentStep (unnamed `data:` messages, `id: <seq>`); heartbeat comment every 15 s.
    Resumes after `Last-Event-ID` or `?after=`. `follow=false` closes once the run is no longer running."""
    if store.investigation(investigation_id) is None:
        raise not_found("investigation", investigation_id)
    start = int(last_event_id) if (last_event_id or "").isdigit() else after
    hb = get_settings().sse_heartbeat_s
    loop = asyncio.get_running_loop()
    if get_settings().serverless:
        return _sse(_serverless_steps(investigation_id, request, start, follow))

    async def gen():
        sent, last_beat = start, loop.time()
        yield HEARTBEAT
        while True:
            if await request.is_disconnected():
                break
            inv = store.investigation(investigation_id)
            new = [s for s in inv["steps"] if s["seq"] > sent]
            for s in new:
                yield format_event(S.dump(S.AgentStep.model_validate(s)), id=s["seq"])
                sent = s["seq"]
            if not follow and inv["status"] != "running" and not new:
                break
            if loop.time() - last_beat >= hb:
                yield HEARTBEAT
                last_beat = loop.time()
            await asyncio.sleep(0.1)

    return _sse(gen())


async def _serverless_steps(investigation_id: str, request: Request, start: int, follow: bool) -> AsyncIterator[str]:
    """Serverless investigation stream. If the run is recorded as running and nobody drives it, this request drives
    it (agents/runs.drive, on a worker thread) and streams the steps from memory; otherwise it follows the steps
    another instance writes to agent_steps. A driving request stays open until the run is saved, even if the
    viewer leaves; a following one ends after SSE_MAX_S (EventSource reconnects with Last-Event-ID)."""
    import threading

    from starlette.concurrency import run_in_threadpool

    from . import persist
    from .agents import runs
    s = get_settings()
    loop = asyncio.get_running_loop()
    t0 = last_beat = loop.time()
    sent = start
    driver: threading.Thread | None = None
    inv = store.investigation(investigation_id)
    if inv and inv["status"] == "running" and not runs.is_driving(investigation_id):
        driver = threading.Thread(target=runs.drive, args=(investigation_id,), daemon=True,
                                  name=f"drive-{investigation_id}")
        driver.start()
        await asyncio.sleep(0.2)            # let it take the lease (or find it taken)
    yield HEARTBEAT
    try:
        while True:
            alive = driver is not None and driver.is_alive()
            if runs.is_driving(investigation_id):
                inv = store.investigation(investigation_id) or {"steps": [], "status": "running"}
                new, status = [x for x in inv["steps"] if x["seq"] > sent], inv["status"]
            else:
                new, status = await run_in_threadpool(persist.steps_after, investigation_id, sent)
            for x in new:
                yield format_event(S.dump(S.AgentStep.model_validate(x)), id=x["seq"])
                sent = x["seq"]
            if not alive:
                if not follow and status != "running" and not new:
                    break
                if loop.time() - t0 >= s.sse_max_s or await request.is_disconnected():
                    break
            if loop.time() - last_beat >= s.sse_heartbeat_s:
                yield HEARTBEAT
                last_beat = loop.time()
            await asyncio.sleep(0.15 if runs.is_driving(investigation_id) else 1.0)
    finally:
        if driver is not None and driver.is_alive():
            # keep the function alive until the run is saved; shielded, because a viewer leaving cancels the stream
            import anyio
            with anyio.CancelScope(shield=True):
                await run_in_threadpool(driver.join, max(5.0, s.sse_max_s + 25 - (loop.time() - t0)))


# ---------- mitigation
@router.get("/mitigation/actions")
def actions():
    return out(S.Action, store.actions)


def _investigation_of(inc: dict) -> dict | None:
    return store.investigation(inc["investigation_id"]) if inc.get("investigation_id") else None


@router.post("/mitigation/simulate")
def simulate(body: S.SimulateRequest):
    """Scenario engine (B8): `reductions` = fraction (0–1) of each source removed, or `action_ids` from the catalogue."""
    from .agents.mitigation import simulate as run_scenario
    from .engines.actions import by_id
    inc = _incident(body.incident_id)
    bad = {c: v for c, v in body.reductions.items() if not 0 <= v <= 1}
    if bad:
        raise err(422, "validation_error", "reductions are fractions between 0 and 1", {"invalid": bad})
    unknown = [a for a in body.action_ids or [] if a not in by_id()]
    if unknown:
        raise err(422, "validation_error", "unknown action ids", {"unknown": unknown})
    return out(S.ScenarioResult, run_scenario(inc, _investigation_of(inc), action_ids=body.action_ids,
                                              reductions=body.reductions))


@router.post("/mitigation/optimise")
def optimise(body: S.OptimiseRequest):
    from .agents.mitigation import build_portfolio
    from .engines.actions import by_id, overridden
    inc = _incident(body.incident_id)
    edits = {}
    for o in body.actions_override or []:
        if o.id not in by_id():
            raise err(422, "validation_error", "unknown action id in actions_override", {"unknown": o.id})
        e = o.model_dump(exclude_none=True, exclude={"id"})
        a = {**by_id()[o.id], **e}
        if a["effect_low"] > a["effect_high"]:
            raise err(422, "validation_error", "effect_low must not exceed effect_high", {"id": o.id})
        edits[o.id] = e
    with overridden(edits):
        pf = build_portfolio(inc, _investigation_of(inc), body.budget_inr, body.max_lead_time_h, body.objective)
    if pf is not None and edits:
        pf["id"] += "_edited"
        pf["scenario"]["assumptions"].append(
            "Edited assumptions used for: " + ", ".join(sorted(edits)) + " (values set in the Mitigation Studio).")
    if pf is None:
        raise err(422, "infeasible", "No action portfolio fits this budget and lead time",
                  {"budget_inr": body.budget_inr, "max_lead_time_h": body.max_lead_time_h})
    inv = _investigation_of(inc)
    if inv is not None:                     # keep it so it can be approved or assigned
        pfs = [p for p in inv.get("portfolios") or [] if p["id"] != pf["id"]]
        inv["portfolios"] = pfs + [pf]
    return out(S.Portfolio, pf)


# ---------- verification
@router.get("/verification/{incident_id}")
def verification(incident_id: str):
    """B14: DiD against the best-matched control ward, bootstrap CI, before/after curves, explicit warnings."""
    from .agents.verification import verify_incident
    inc = _incident(incident_id)
    if inc["status"] not in ("action_assigned", "verifying", "closed"):
        raise err(404, "no_verification", "No verification yet: actions must be assigned first",
                  {"status": inc["status"]})
    try:
        v = verify_incident(inc, store)
    except Exception as e:          # noqa: BLE001 — not enough data yet
        v = store.verifications.get(incident_id)
        if v is None:
            raise err(404, "no_verification", "Not enough readings before and after the actions yet",
                      {"reason": str(e)[:200]})
    store.verifications[incident_id] = v
    if inc["status"] == "action_assigned":
        store.set_status(inc, "verifying")
    return out(S.Verification, v)


# ---------- alerts + push
@router.get("/alerts")
def list_alerts(ward_id: str | None = None, audience: str | None = Query(None, pattern="^(citizen|authority)$")):
    rows = [a for a in store.alerts if (ward_id is None or a["ward_id"] == ward_id)
            and (audience is None or a["audience"] == audience)]
    return out(S.Alert, sorted(rows, key=lambda a: a["created_at"], reverse=True))


@router.post("/alerts", status_code=201)
def create_alert(body: S.AlertCreateRequest, role: str | None = Header(None, alias=AUTHORITY_HEADER)):
    if (role or "").lower() != "authority":
        raise err(403, "forbidden", f"Creating alerts needs the authority role ({AUTHORITY_HEADER}: authority)")
    tr, meta = gateway.generate("translate_alert", {"text": body.message_en, "glossary": {}}, Translation)
    alert = {"id": f"al_{uuid.uuid4().hex[:10]}", "audience": "citizen", "ward_id": body.ward_id, "kind": body.kind,
             "severity": body.severity, "message": {"en": body.message_en, "hi": tr["hi"], "te": tr["te"]},
             "created_at": now_iso()}
    store.alerts.append(alert)
    from .persist import save_alert
    save_alert(alert)
    intel_bus.publish("alert_created", alert)
    from . import push
    store.last_push[alert["id"]] = push.send_alert(alert).as_dict()
    return out(S.Alert, alert, status=201)


@router.post("/push/subscribe", status_code=204)
def push_subscribe(body: S.PushSubscription):
    """Browser PushSubscription JSON; optional `ward_id` and `lang` (en/hi/te) choose which alerts and language."""
    from . import push
    if not (body.keys or {}).get("p256dh") or not (body.keys or {}).get("auth"):
        raise err(422, "validation_error", "subscription keys p256dh and auth are required")
    push.subscribe(body.model_dump())
    return Response(status_code=204)


@router.get("/push/vapid-public-key")
def push_public_key():
    """Additive: the VAPID public key for `pushManager.subscribe({applicationServerKey})`."""
    from . import push
    return {"public_key": push.public_key()}


# ---------- citizen reports
MAX_PHOTO_BYTES = 8 * 1024 * 1024


@router.post("/reports", status_code=201)
async def create_report(kind: str = Form(...), lat: float = Form(..., ge=-90, le=90),
                        lng: float = Form(..., ge=-180, le=180), lang: S.Lang = Form("en"),
                        consent: bool = Form(False), text: str | None = Form(None),
                        photo: UploadFile | None = File(None)):
    """B17: consent required; photo EXIF-stripped and stored; vision label; duplicates (≤ 300 m, ≤ 2 h); linked to
    an open incident ≤ 2 km."""
    from starlette.concurrency import run_in_threadpool
    from . import reports
    if not consent:
        raise err(422, "consent_required", "Consent is required to submit a report")
    if kind not in ("burning", "dust", "smoke", "other"):
        raise err(422, "validation_error", "kind must be burning, dust, smoke or other")
    data = None
    if photo is not None:
        data = await photo.read(MAX_PHOTO_BYTES + 1)
        if len(data) > MAX_PHOTO_BYTES:
            raise err(413, "photo_too_large", "Photo must be 8 MB or smaller")
        data = data or None
    try:
        rep = await run_in_threadpool(reports.create, store, kind=kind, lat=lat, lng=lng, lang=lang, text=text,
                                      photo=data)
    except reports.BadImage:
        raise err(422, "bad_image", "The photo could not be read as an image")
    if rep.get("incident_id") and rep["status"] == "linked":
        inc = store.incidents.get(rep["incident_id"])
        if inc:
            intel_bus.publish("incident_updated", dict(inc))
    return out(S.CitizenReport, rep, status=201)


@router.get("/reports/{report_id}/photo")
def report_photo(report_id: str):
    """Additive: locally stored, EXIF-free report photo (when Supabase Storage is not configured)."""
    from fastapi.responses import FileResponse
    from .reports import UPLOAD_DIR
    path = UPLOAD_DIR / f"{report_id}.jpg"
    if report_id not in store.reports or not path.exists():
        raise not_found("report photo", report_id)
    return FileResponse(path, media_type="image/jpeg")


@router.get("/reports")
def list_reports(ids: str | None = None, incident_id: str | None = None):
    """`?ids=a,b` or (additive, C) `?incident_id=` for the reports linked to an incident (duplicates included)."""
    if incident_id:
        rows = sorted((r for r in store.reports.values() if r.get("incident_id") == incident_id),
                      key=lambda r: r["created_at"], reverse=True)
    elif ids:
        wanted = [i for i in (x.strip() for x in ids.split(",")) if i]
        rows = [store.reports[i] for i in wanted if i in store.reports]
    else:
        rows = sorted(store.reports.values(), key=lambda r: r["created_at"], reverse=True)
    return out(S.CitizenReport, rows)


# ---------- assistant, brief, metrics
@router.post("/assistant/ask")
async def ask(body: S.AskRequest):
    """SSE: `data: {"delta": "..."}` … then `data: {"done": true, "citations": [...], "tools_used": [...]}`.
    B16: tools chosen by the LLM (validated) or keyword routing; numbers only from tool results."""
    from starlette.concurrency import run_in_threadpool
    from .agents.assistant import answer
    res = await run_in_threadpool(answer, body.question, body.lang, body.ward_id, store)

    async def gen():
        words = res["answer"].split(" ")
        for i in range(0, len(words), 4):
            chunk = " ".join(words[i:i + 4]) + (" " if i + 4 < len(words) else "")
            yield format_event({"delta": chunk})
            await asyncio.sleep(0.03)
        yield format_event({"done": True, "citations": res["citations"], "tools_used": res["tools_used"],
                            "ward_id": res["ward_id"], "answer_source": res["answer_source"]})

    return _sse(gen())


@router.get("/brief/today")
def brief_today():
    """B15: cited one-page brief from live incidents, hotspots, episodes, actions and verification."""
    from .agents.brief import build_brief
    return out(S.Report, build_brief(store))


@router.get("/intel/metrics")
def intel_metrics():
    from . import evaluation
    from .engines import attribution
    trained = attribution.metrics() + evaluation.metrics()
    have = {(m["model"], m["metric"]) for m in trained}
    rows = trained + [m for m in store.metrics if (m["model"], m["metric"]) not in have]
    return out(S.ModelMetric, rows)


async def intel_events(q: asyncio.Queue, heartbeat_s: float, limit: int | None = None) -> AsyncIterator[str]:
    yield HEARTBEAT
    n = 0
    while limit is None or n < limit:
        try:
            event, data = await asyncio.wait_for(q.get(), timeout=heartbeat_s)
        except asyncio.TimeoutError:
            yield HEARTBEAT
            continue
        model = S.Alert if event == "alert_created" else S.Incident
        yield format_event(S.dump(model.model_validate(data)), event=event)
        n += 1


@router.get("/intel/stream")
async def intel_stream(request: Request):
    """SSE named events: incident_opened, incident_updated (Incident), alert_created (Alert)."""
    q = intel_bus.subscribe()
    s = get_settings()

    async def gen():
        try:
            async for chunk in intel_events(q, s.sse_heartbeat_s):
                yield chunk
        finally:
            intel_bus.unsubscribe(q)

    async def serverless_gen():
        """Serverless: other instances' changes arrive by re-checking shared state every few seconds
        (shared.sync -> shared.reload publishes the differences); ends before the function time limit."""
        from starlette.concurrency import run_in_threadpool
        from . import shared
        loop = asyncio.get_running_loop()
        t0 = last_beat = loop.time()
        try:
            yield HEARTBEAT
            while loop.time() - t0 < s.sse_max_s and not await request.is_disconnected():
                try:
                    event, data = await asyncio.wait_for(q.get(), timeout=3.0)
                except asyncio.TimeoutError:
                    await run_in_threadpool(shared.sync)
                    if loop.time() - last_beat >= s.sse_heartbeat_s:
                        yield HEARTBEAT
                        last_beat = loop.time()
                    continue
                model = S.Alert if event == "alert_created" else S.Incident
                yield format_event(S.dump(model.model_validate(data)), event=event)
        finally:
            intel_bus.unsubscribe(q)

    if s.serverless:
        return _sse(serverless_gen())

    return _sse(gen())


# ---------- dev
@router.post("/intel/dev/inject-event")
def inject_event(body: S.PollutionEvent | None = None):
    """Dev only (ENABLE_DEV_ROUTES): inject a PollutionEvent. No body = the Diwali fixture event, stamped now."""
    if not get_settings().enable_dev_routes:
        raise err(404, "not_found", "Dev routes are disabled")
    if body is None:
        ev = dict(store.pollution_event)
        ev.update(id=f"evt_inj_{uuid.uuid4().hex[:8]}", detected_at=now_iso())
        body = S.PollutionEvent.model_validate(ev)
    return out(S.Incident, on_pollution_event(body).model_dump(mode="json"))
