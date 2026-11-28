"""Processing after new data arrives (live ingestion or a replay step), in order:
simulated sensors (A5) -> station health (A5) -> NAQI (A4) -> anomaly detection (A7) -> hotspots (A9) -> SSE (A8).
Each hour between store.processed_until and `upto` is processed once."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from .core.config import GEO_DIR
from .store import Store, hour_floor

log = logging.getLogger("vayunetra.pipeline")


def geo_built_at() -> datetime:
    return datetime.fromtimestamp((GEO_DIR / "wards.geojson").stat().st_mtime, tz=timezone.utc)


def process(store: Store, upto: datetime) -> None:
    from .engines import airquality, health, simulator
    upto = hour_floor(upto)
    simulator.run(store, store.processed_until, upto)
    health.check_all(store, upto)
    airquality.compute_all(store, upto)
    with store.lock:
        store.processed_until = upto
