"""Processing after new data arrives (live ingestion or a replay step), in order:
simulated sensors (A5) -> station health (A5) -> per-hour anomaly detection (A7) -> NAQI (A4) -> hotspots (A9)
-> SSE (A8). Each hour between store.processed_until and `upto` is processed once.
`detect_from` limits anomaly detection to hours >= that time (a replay's 72 h baseline is never scanned)."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from .core import events
from .core.config import GEO_DIR
from .store import Store, hour_floor

log = logging.getLogger("vayunetra.pipeline")


def geo_built_at() -> datetime:
    return datetime.fromtimestamp((GEO_DIR / "wards.geojson").stat().st_mtime, tz=timezone.utc)


def hours_between(since: datetime | None, upto: datetime, backfill_h: int = 1) -> list[datetime]:
    upto = hour_floor(upto)
    t = hour_floor(since) + timedelta(hours=1) if since else upto - timedelta(hours=backfill_h - 1)
    out = []
    while t <= upto:
        out.append(t)
        t += timedelta(hours=1)
    return out


def process(store: Store, upto: datetime, detect_from: datetime | None = None) -> None:
    from .engines import airquality, health, simulator
    upto = hour_floor(upto)
    with store.lock:
        since = store.processed_until
        if detect_from is not None:
            store.derived["detect_from"] = hour_floor(detect_from)
    if since is not None and since >= upto:
        return
    from .engines import anomaly
    simulator.run(store, since, upto)
    detect_from = store.derived.get("detect_from")
    from .engines import hotspots
    for h in hours_between(since, upto):        # first live run: only the latest hour is scanned
        health.check_all(store, h)
        if detect_from is None or h >= detect_from:
            anomaly.detect(store, h)
        hotspots.detect(store, h)
    cur = airquality.compute_all(store, upto)
    with store.lock:
        store.processed_until = upto
    events.emit("naqi_updated", naqi_payload(cur))


def naqi_payload(cur: dict) -> dict:
    """SSE `naqi_updated`: {at, wards: [{ward_id, naqi}]} — the same items as GET /api/air/wards."""
    from . import schemas as s
    from .core import clock
    return {"at": clock.iso(cur["at"]),
            "wards": [s.WardNaqi(ward_id=wid, naqi=n) for wid, n in sorted(cur["ward"].items())]}
