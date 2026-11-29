"""Integration I2 (laptop 3 spec §I): Part B's Intelligence API served from Part A's app, in-process.

  - PORTS_MODE=inproc: B calls vayunetra_api.engines.ports_impl directly (http mode would call this server itself)
  - B's router (prefix /api, master §8.2) is mounted next to A's routes; paths do not overlap
  - B's ApiException keeps B's error codes (A's generic HTTP handler would otherwise flatten them)
  - at startup: vayunetra_intel.on_pollution_event is registered on A's event bus, and B's persisted incidents and
    citizen reports are loaded (what B's dev_app did on its own)
Switch off with MOUNT_INTEL=false (A's own test suite does, so Part A's tests stay isolated from Part B).
"""
from __future__ import annotations

import importlib
import logging
import os
import sys

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .core import events
from .core.config import REPO_DIR, get_settings

log = logging.getLogger("vayunetra.integration")
_mounted = False
_off = None


def _import_intel():
    try:
        return importlib.import_module("vayunetra_intel")
    except ImportError:
        path = str(REPO_DIR / "services" / "intel")
        if path not in sys.path:
            sys.path.insert(0, path)
        return importlib.import_module("vayunetra_intel")


def mount(app: FastAPI) -> bool:
    """Mount B's router on A's app. Returns False (and logs why) when B cannot be loaded."""
    global _mounted
    if not get_settings().mount_intel:
        return False
    if os.environ.get("PORTS_MODE", "inproc") != "inproc":
        log.warning("PORTS_MODE=%s overridden to inproc: B now runs inside A's app", os.environ["PORTS_MODE"])
    os.environ["PORTS_MODE"] = "inproc"
    try:
        intel = _import_intel()
        router = intel.router
        from vayunetra_intel import errors as ierr
    except Exception as e:  # missing B dependencies: A still serves its own API
        log.error("Part B not mounted (%s: %s); install the root requirements.txt", type(e).__name__, e)
        return False

    @app.exception_handler(ierr.ApiException)
    async def _intel_api(_: Request, e: ierr.ApiException):
        return JSONResponse(ierr.body(e.code, e.message, e.extra), status_code=e.status_code)

    app.include_router(router)
    _mounted = True
    log.info("Part B (vayunetra_intel %s) mounted in-process", getattr(intel, "__version__", "?"))
    return True


def install_dev_routes(app: FastAPI) -> None:
    """Additive dev route (off with ENABLE_DEV_ROUTES=false): POST /api/dev/demo-reset -> reset_demo()."""
    if not get_settings().enable_dev_routes:
        return

    @app.post("/api/dev/demo-reset", tags=["dev"])
    def demo_reset():
        return reset_demo()


def mounted() -> bool:
    return _mounted


def start() -> None:
    """Lifespan startup: B's event handler on A's bus, B's persisted state."""
    global _off
    if not _mounted:
        return
    from vayunetra_intel import on_pollution_event
    from vayunetra_intel.persist import load_all
    from vayunetra_intel.reports import load as load_reports
    from vayunetra_intel.store import store as intel_store

    def handler(ev):
        try:
            on_pollution_event(ev)
        except Exception:
            log.exception("Part B failed to handle pollution_event %s", getattr(ev, "id", "?"))

    _off = events.on("pollution_event", handler)
    n = load_all(intel_store)
    load_reports(intel_store)
    log.info("B's on_pollution_event registered on A's bus; %d persisted incident(s) loaded", n)


def stop() -> None:
    global _off
    if _off:
        _off()
        _off = None


def reset_demo() -> dict:
    """Cold start for the demo (master §13, laptop 3 spec I3/I6): stop A's replay, restore B's demo seed (its fixture
    incidents) in memory, forget handled event ids, and delete B's persisted *replay* incidents (is_replay) with their
    investigations, so replaying Diwali opens a fresh incident again. Real (non-replay) incidents are kept; citizen
    reports linked to a replay incident are unlinked, never deleted. Uses only Part B's own store, intake and tables."""
    from . import replay
    replay.stop()
    if not _mounted:
        return {"replay": "stopped", "intel": "not mounted"}
    from sqlalchemy import delete, select, update
    from vayunetra_intel import db as idb
    from vayunetra_intel.intake import reset_seen
    from vayunetra_intel.store import store as intel_store
    removed: list[str] = []
    with idb.session_scope() as s:
        inc_ids = [r[0] for r in s.execute(select(idb.incidents.c.id).where(idb.incidents.c.is_replay.is_(True)))]
        inv_ids = [r[0] for r in s.execute(select(idb.investigations.c.id).where(idb.investigations.c.incident_id.in_(inc_ids)))]
        for t in (idb.agent_steps, idb.evidence, idb.hypotheses):
            s.execute(delete(t).where(t.c.investigation_id.in_(inv_ids)))
        for t in (idb.portfolios, idb.assignments, idb.reports):
            s.execute(delete(t).where(t.c.incident_id.in_(inc_ids)))
        s.execute(update(idb.citizen_reports).where(idb.citizen_reports.c.incident_id.in_(inc_ids)).values(incident_id=None))
        s.execute(delete(idb.investigations).where(idb.investigations.c.id.in_(inv_ids)))
        s.execute(delete(idb.incidents).where(idb.incidents.c.id.in_(inc_ids)))
        removed = inc_ids
    intel_store.reset()
    reset_seen()
    from vayunetra_intel.persist import load_all
    load_all(intel_store)     # real persisted incidents come back on top of the demo seed
    log.info("demo reset: replay stopped, %d replay incident(s) removed from Part B", len(removed))
    return {"replay": "stopped", "intel": "reset", "replay_incidents_removed": removed}


def intel_version() -> str | None:
    if not _mounted:
        return None
    return getattr(sys.modules.get("vayunetra_intel"), "__version__", None)
