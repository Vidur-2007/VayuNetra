"""Ingestion runner: every provider once on start, then hourly (APScheduler). Each provider fails independently;
its SourceStatus records the outcome. After ingestion the processing pipeline runs (simulator, health, NAQI,
anomalies, hotspots) and new rows are written through to Postgres."""
from __future__ import annotations

import logging
import threading
from datetime import timedelta

from apscheduler.schedulers.background import BackgroundScheduler

from .. import persist, pipeline
from .. import schemas as s
from ..core import clock
from ..store import Store
from . import firms, openaq, openmeteo
from .http import ProviderError

log = logging.getLogger("vayunetra.ingest")
_run_lock = threading.Lock()

LICENCES = {
    "openaq": "CC BY 4.0 (OpenAQ); data from CPCB/TSPCB station owners",
    "open-meteo-weather": "CC BY 4.0 (Open-Meteo)",
    "open-meteo-cams": "CC BY 4.0 (Open-Meteo; CAMS, Copernicus Atmosphere Monitoring Service)",
    "nasa-firms": "NASA open data (cite LANCE FIRMS)",
    "osm": "ODbL 1.0 (OpenStreetMap contributors)",
    "sensor-sim": "VayuNetra simulated data",
}


def _status(store: Store, provider: str, ok: bool, fetched_at=None, stale: bool = False) -> None:
    prev = store.status.get(provider)
    last = clock.iso(fetched_at) if ok and fetched_at else (prev.last_success if prev else None)
    store.set_status(s.SourceStatus(provider=provider, last_success=last, is_simulated=provider == "sensor-sim",
                                    licence=LICENCES[provider], ok=ok and not stale))


def ingest_open_meteo(store: Store) -> None:
    for provider, cells, fetch_fn, parse_fn in (
            ("open-meteo-weather", openmeteo.grid_cells(), openmeteo.fetch_weather, openmeteo.parse_weather),
            ("open-meteo-cams", openmeteo.cams_cells(), openmeteo.fetch_cams, openmeteo.parse_cams)):
        try:
            f = fetch_fn(cells)
            n = parse_fn(store, cells, f)
            _status(store, provider, True, f.fetched_at, f.stale)
            log.info("%s: %d rows%s", provider, n, " (stale snapshot)" if f.stale else "")
        except ProviderError as e:
            _status(store, provider, False)
            log.warning("%s", e)


def ingest_openaq(store: Store) -> None:
    if not openaq.enabled():
        _status(store, "openaq", False)
        log.warning("openaq: OPENAQ_API_KEY not set; no ground stations")
        return
    try:
        n, stale, fetched_at = openaq.ingest(store)
        _status(store, "openaq", True, fetched_at, stale)
        log.info("openaq: %d readings from %d stations", n, sum(1 for x in store.stations.values() if x.provider == "openaq"))
    except ProviderError as e:
        _status(store, "openaq", False)
        log.warning("%s", e)


def ingest_firms(store: Store, days: int = 2) -> None:
    if not firms.enabled():
        _status(store, "nasa-firms", False)
        log.warning("nasa-firms: FIRMS_MAP_KEY not set; no fires")
        return
    ok_any, stale_any, last = False, False, None
    for source in firms.SOURCES:
        try:
            f = firms.fetch_source(source, days)
            firms.parse(store, source, f)
            ok_any, stale_any, last = True, stale_any or f.stale, f.fetched_at
        except ProviderError as e:
            log.warning("%s", e)
    _status(store, "nasa-firms", ok_any, last, stale_any)


def run_all(store: Store, *, firms_days: int = 2) -> None:
    with _run_lock:
        before = store.processed_until
        ingest_open_meteo(store)
        ingest_openaq(store)
        ingest_firms(store, firms_days)
        _status(store, "osm", True, pipeline.geo_built_at())
        store.prune()
        now = clock.now()
        pipeline.process(store, now)
        persist.flush_store(store, before or now - timedelta(hours=72), now)


_scheduler: BackgroundScheduler | None = None


def start(store: Store) -> BackgroundScheduler:
    """Run once now (background thread, so startup is not blocked), then hourly at :07."""
    global _scheduler
    threading.Thread(target=lambda: _safe(store, firms_days=7), name="ingest-initial", daemon=True).start()
    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(lambda: _safe(store), "cron", minute=7, id="ingest", max_instances=1, coalesce=True)
    _scheduler.start()
    return _scheduler


def _safe(store: Store, **kw) -> None:
    try:
        run_all(store, **kw)
    except Exception:
        log.exception("ingestion run failed")


def stop() -> None:
    if _scheduler:
        _scheduler.shutdown(wait=False)
