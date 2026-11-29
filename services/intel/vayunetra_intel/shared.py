"""Hooks for running Part B across many short-lived instances (serverless / Vercel).

The host app installs them (Part A's serverless.py, integration mode); without a host they are no-ops, so B's own
dev app and tests behave exactly as before.

    changed()                  after B saves incidents / investigations / alerts / assignments / reports: other
                               instances reload B's state (reload() below) on their next request
    acquire/renew/release      leases (who drives an investigation right now); without a host: always granted
    event_stations(event_ids)  station ids of A's PollutionEvents (an incident opened on another instance)
    sync()                     pick up other instances' changes now (long-lived SSE requests call it periodically)
"""
from __future__ import annotations

import logging
from collections.abc import Callable

log = logging.getLogger("vayunetra.intel.shared")

_on_change: Callable[[], None] | None = None
_acquire: Callable[[str, str, float], bool] | None = None
_renew: Callable[[str, str], None] | None = None
_release: Callable[[str, str], None] | None = None
_event_stations: Callable[[list[str]], list[str]] | None = None
_sync: Callable[[], object] | None = None


def install(*, on_change=None, acquire=None, renew=None, release=None, event_stations=None, sync=None) -> None:
    global _on_change, _acquire, _renew, _release, _event_stations, _sync
    _on_change, _acquire, _renew, _release, _event_stations = on_change, acquire, renew, release, event_stations
    _sync = sync


def sync() -> None:
    if _sync is not None:
        try:
            _sync()
        except Exception:      # noqa: BLE001
            log.warning("state sync failed", exc_info=True)


def changed() -> None:
    if _on_change is None:
        return
    try:
        _on_change()
    except Exception:          # noqa: BLE001 — never break the write that triggered it
        log.warning("could not publish a Part B state change", exc_info=True)


def acquire(name: str, holder: str, timeout_s: float) -> bool:
    return True if _acquire is None else _acquire(name, holder, timeout_s)


def renew(name: str, holder: str) -> None:
    if _renew is not None:
        try:
            _renew(name, holder)
        except Exception:      # noqa: BLE001
            log.warning("could not renew lease %s", name)


def release(name: str, holder: str) -> None:
    if _release is not None:
        try:
            _release(name, holder)
        except Exception:      # noqa: BLE001
            log.warning("could not release lease %s", name)


def event_stations(event_ids: list[str]) -> list[str]:
    if _event_stations is None or not event_ids:
        return []
    try:
        return _event_stations(event_ids)
    except Exception:          # noqa: BLE001
        return []


# fields of the store that belong to this process's in-flight work, not to the shared database state
_LOCAL_FIELDS = ("event_stations", "graph_assignments", "last_push", "approval_clock")


def reload(store) -> dict[str, int]:
    """Rebuild B's in-memory state from the database (another instance changed it) and publish what changed on
    /api/intel/stream. Investigations this process is driving keep their live in-memory copy."""
    from .agents import runs
    from .persist import load_all
    from .reports import load as load_reports
    from .sse import intel_bus
    from .store import StubStore

    fresh = StubStore()
    load_all(fresh)
    load_reports(fresh)
    with store.lock:
        before = {k: dict(v) for k, v in store.incidents.items()}
        alerts_before = {a["id"] for a in store.alerts}
        keep = {i: store.investigations[i] for i in runs.driving() if i in store.investigations}
        local = {f: getattr(store, f) for f in _LOCAL_FIELDS}
        for k, v in vars(fresh).items():
            if k != "lock":
                setattr(store, k, v)
        for f, v in local.items():
            if f == "event_stations":
                v = {**fresh.event_stations, **v}
            setattr(store, f, v)
        store.investigations.update(keep)
        incidents = [dict(i) for i in store.incidents.values()]
        new_alerts = [dict(a) for a in store.alerts if a["id"] not in alerts_before]
    opened = updated = 0
    for inc in incidents:
        old = before.get(inc["id"])
        if old is None:
            intel_bus.publish("incident_opened", inc)
            opened += 1
        elif old != inc:
            intel_bus.publish("incident_updated", inc)
            updated += 1
    for a in new_alerts:
        intel_bus.publish("alert_created", a)
    return {"incidents_opened": opened, "incidents_updated": updated, "alerts": len(new_alerts)}
