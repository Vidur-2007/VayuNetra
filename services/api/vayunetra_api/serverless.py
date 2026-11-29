"""Serverless mode (Vercel): the combined backend runs as short-lived function instances.

A long-running server keeps everything in memory and works in background threads. On Vercel an instance may be
frozen as soon as it has answered and many instances run side by side, so with SERVERLESS=true:

- Shared state lives in the `app_state` table (supabase/migrations/0002_serverless.sql), each key with a version:
    live    the processed live store after the latest ingestion (zlib-compressed pickle)
    replay  the shared replay state {active, episode_id, clock, step_h}
    intel   bumped whenever Part B saves something (its own tables are the state)
  `sync()` runs at the start of requests (throttled to SYNC_INTERVAL_S) and on a timer inside SSE streams: when a
  version moved it loads the snapshot / rebuilds the replay / reloads Part B, and tells this instance's SSE viewers.
- Ingestion runs in a request: `refresh()` from GET /api/cron/refresh (Vercel Cron) or POST /api/refresh (any
  visitor's page, only when the snapshot is older than REFRESH_AFTER_MIN). It ingests, publishes the snapshot, then
  drives investigations that are waiting, inside the same request.
- Leases (`acquire`/`renew`/`release`) make sure one request ingests and one request drives each investigation; a
  lease nobody renews expires, so a request cut off by the time limit never blocks the next one.

Nothing here runs unless settings.serverless is true; local development keeps the single-process behaviour.
"""
from __future__ import annotations

import json
import logging
import pickle
import threading
import time
import uuid
import zlib
from datetime import datetime, timedelta, timezone

from sqlalchemy import Column, DateTime, LargeBinary, MetaData, Table, Text, BigInteger, create_engine, select, update, delete
from sqlalchemy.engine import Engine

from . import schemas as s
from . import store as store_mod
from .core import events
from .core.config import get_settings

log = logging.getLogger("vayunetra.serverless")

KEY_LIVE, KEY_REPLAY, KEY_INTEL = "live", "replay", "intel"
INGEST_LEASE_S = 280.0
_meta = MetaData()
app_state = Table(
    "app_state", _meta,
    Column("key", Text, primary_key=True),
    Column("version", BigInteger, nullable=False, default=0),
    Column("data", LargeBinary),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

_engine: Engine | None = None
_engine_lock = threading.Lock()
_loaded: dict[str, int] = {KEY_LIVE: -1, KEY_REPLAY: -1, KEY_INTEL: -1}
_last_check = 0.0
_sync_lock = threading.Lock()


def enabled() -> bool:
    return get_settings().serverless


# ---------------------------------------------------------------- the table
def engine() -> Engine:
    """Postgres: Part A's engine (the table comes from migration 0002). SQLite (tests): created here."""
    global _engine
    with _engine_lock:
        if _engine is None:
            url = get_settings().database_url
            if url.startswith("sqlite"):
                _engine = create_engine(url, connect_args={"check_same_thread": False})
                _meta.create_all(_engine)
            else:
                from .core import db
                _engine = db.get_engine()
        return _engine


def use_engine(e: Engine | None) -> None:
    """Tests: bind to another database (None = back to the configured one) and forget what was loaded."""
    global _engine, _last_check
    with _engine_lock:
        _engine = e
        if e is not None:
            _meta.create_all(e)
    _loaded.update({k: -1 for k in _loaded})
    _last_check = 0.0


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _upsert_stmt(e: Engine):
    if e.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    return insert


def put(key: str, data: bytes | None, *, keep_data: bool = False) -> int:
    """Set `data` (or keep it) and bump the version. Returns the new version."""
    e = engine()
    insert = _upsert_stmt(e)
    stmt = insert(app_state).values(key=key, version=1, data=data, updated_at=_now())
    sets = {"version": app_state.c.version + 1, "updated_at": stmt.excluded.updated_at}
    if not keep_data:
        sets["data"] = stmt.excluded.data
    stmt = stmt.on_conflict_do_update(index_elements=[app_state.c.key], set_=sets).returning(app_state.c.version)
    with e.begin() as c:
        return int(c.execute(stmt).scalar_one())


def get(key: str) -> tuple[int, bytes | None, datetime | None]:
    with engine().connect() as c:
        row = c.execute(select(app_state.c.version, app_state.c.data, app_state.c.updated_at)
                        .where(app_state.c.key == key)).first()
    if row is None:
        return 0, None, None
    ts = row.updated_at
    if ts is not None and ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return int(row.version), row.data, ts


def versions() -> dict[str, int]:
    with engine().connect() as c:
        rows = c.execute(select(app_state.c.key, app_state.c.version)
                         .where(app_state.c.key.in_([KEY_LIVE, KEY_REPLAY, KEY_INTEL]))).all()
    out = {KEY_LIVE: 0, KEY_REPLAY: 0, KEY_INTEL: 0}
    out.update({k: int(v) for k, v in rows})
    return out


def _mark_own(key: str, version: int) -> None:
    """This instance made change `version` itself: no need to reload it, unless someone else changed it in between."""
    if _loaded.get(key) == version - 1:
        _loaded[key] = version


# ---------------------------------------------------------------- leases
def acquire(name: str, holder: str, timeout_s: float) -> bool:
    """Take lease `name` unless someone else renewed it within `timeout_s`."""
    e = engine()
    insert = _upsert_stmt(e)
    now = _now()
    key = f"lease:{name}"
    stmt = insert(app_state).values(key=key, version=1, data=holder.encode(), updated_at=now)
    stmt = stmt.on_conflict_do_update(
        index_elements=[app_state.c.key],
        set_={"data": stmt.excluded.data, "updated_at": stmt.excluded.updated_at, "version": app_state.c.version + 1},
        where=(app_state.c.updated_at < now - timedelta(seconds=timeout_s)) | (app_state.c.data == holder.encode()),
    ).returning(app_state.c.key)
    with e.begin() as c:
        return c.execute(stmt).first() is not None


def renew(name: str, holder: str) -> None:
    with engine().begin() as c:
        c.execute(update(app_state).where(app_state.c.key == f"lease:{name}", app_state.c.data == holder.encode())
                  .values(updated_at=_now()))


def release(name: str, holder: str) -> None:
    with engine().begin() as c:
        c.execute(delete(app_state).where(app_state.c.key == f"lease:{name}", app_state.c.data == holder.encode()))


# ---------------------------------------------------------------- live store snapshot
def dump_store(st: store_mod.Store) -> bytes:
    return zlib.compress(pickle.dumps(st, protocol=pickle.HIGHEST_PROTOCOL), 6)


def load_store(blob: bytes) -> store_mod.Store:
    return pickle.loads(zlib.decompress(blob))      # our own snapshot, from our own database


def publish_live(st: store_mod.Store) -> int:
    blob = dump_store(st)
    v = put(KEY_LIVE, blob)
    _mark_own(KEY_LIVE, v)
    log.info("published live snapshot v%d (%.1f MB)", v, len(blob) / 1e6)
    return v


def _apply_live() -> bool:
    v, blob, _ = get(KEY_LIVE)
    _loaded[KEY_LIVE] = v
    if not blob:
        return False
    store_mod.replace_live(load_store(blob))
    if store_mod.current() is store_mod.live and events.bus.subscriber_count:
        from . import pipeline
        from .engines import airquality
        st = store_mod.live
        if st.processed_until is not None:
            events.emit("naqi_updated", pipeline.naqi_payload(airquality.compute_all(st, st.processed_until)))
    return True


# ---------------------------------------------------------------- replay
def publish_replay(st: s.ReplayState) -> None:
    v = put(KEY_REPLAY, json.dumps(st.model_dump(mode="json")).encode())
    _mark_own(KEY_REPLAY, v)


def _apply_replay() -> bool:
    from . import replay
    v, blob, _ = get(KEY_REPLAY)
    _loaded[KEY_REPLAY] = v
    target = s.ReplayState.model_validate(json.loads(blob)) if blob else s.ReplayState(active=False)
    with events.handlers_muted():
        changed = replay.apply_shared(target)
    if changed:
        events.emit("replay_tick", replay.state())
    return changed


# ---------------------------------------------------------------- Part B
def _intel_changed() -> None:
    v = put(KEY_INTEL, None, keep_data=True)
    _mark_own(KEY_INTEL, v)


def _apply_intel() -> bool:
    v, _, _ = get(KEY_INTEL)
    _loaded[KEY_INTEL] = v
    from . import integration
    if not integration.mounted():
        return False
    from vayunetra_intel import shared
    from vayunetra_intel.store import store as intel_store
    shared.reload(intel_store)
    return True


def _event_stations(event_ids: list[str]) -> list[str]:
    wanted = set(event_ids)
    out: list[str] = []
    for st in (store_mod.current(), store_mod.live):
        for ev in st.events:
            if ev.id in wanted:
                out += [x for x in ev.station_ids or [] if x not in out]
    return out


def install_intel_hooks() -> None:
    """Called once Part B is mounted (integration.start)."""
    from vayunetra_intel import shared
    shared.install(on_change=_intel_changed, acquire=acquire, renew=renew, release=release,
                   event_stations=_event_stations, sync=lambda: sync(force=True))


# ---------------------------------------------------------------- sync
def sync(force: bool = False) -> set[str]:
    """Load whatever other instances changed since this one last looked. Cheap when nothing changed (one query,
    at most every SYNC_INTERVAL_S). Never raises: a database hiccup just serves what this instance has."""
    global _last_check
    if not enabled():
        return set()
    now = time.monotonic()
    if not force and now - _last_check < get_settings().sync_interval_s:
        return set()
    with _sync_lock:
        if not force and now - _last_check < get_settings().sync_interval_s:
            return set()
        _last_check = time.monotonic()
        try:
            v = versions()
        except Exception as e:      # noqa: BLE001
            log.warning("state sync skipped: %s", type(e).__name__)
            return set()
        applied: set[str] = set()
        for key, fn in ((KEY_LIVE, _apply_live), (KEY_REPLAY, _apply_replay), (KEY_INTEL, _apply_intel)):
            if v[key] != _loaded[key]:
                try:
                    if fn():
                        applied.add(key)
                except Exception:   # noqa: BLE001
                    log.exception("could not apply shared %s state", key)
        return applied


# ---------------------------------------------------------------- refresh (ingestion)
def snapshot_age() -> timedelta | None:
    _, blob, ts = get(KEY_LIVE)
    return None if not blob or ts is None else _now() - ts


def refresh(force: bool = False, drive_budget_s: float = 200.0) -> dict:
    """Ingest every provider into the live store, publish the snapshot, then drive waiting investigations.
    force=False (visitors): only when the snapshot is older than REFRESH_AFTER_MIN. One refresh at a time."""
    if not enabled():
        return {"status": "not_serverless"}
    t0 = time.monotonic()
    age = snapshot_age()
    if not force and age is not None and age < timedelta(minutes=get_settings().refresh_after_min):
        return {"status": "fresh", "age_s": int(age.total_seconds())}
    holder = uuid.uuid4().hex
    if not acquire("ingest", holder, INGEST_LEASE_S):
        return {"status": "busy"}
    try:
        sync(force=True)
        from . import persist
        from .engines import model_metrics
        from .ingest import runner
        first = age is None
        if first:                                   # what a long-running server does once at startup
            persist.submit("wards", persist.ward_rows())
            persist.submit("model_metrics", model_metrics.db_rows())
        st = store_mod.live
        runner.run_all(st, firms_days=7 if first else 2)
        v = publish_live(st)
        renew("ingest", holder)
        driven = drive_pending(deadline=t0 + drive_budget_s)
        return {"status": "refreshed", "version": v, "investigations_driven": driven,
                "seconds": round(time.monotonic() - t0, 1)}
    finally:
        release("ingest", holder)


def drive_pending(deadline: float) -> list[str]:
    """Run investigations recorded as running that nobody drives (opened by this ingestion, or cut off earlier)."""
    from . import integration
    if not integration.mounted():
        return []
    from vayunetra_intel.agents import runs
    done = []
    for inv_id in runs.pending():
        if time.monotonic() > deadline:
            break
        try:
            if runs.drive(inv_id):
                done.append(inv_id)
        except Exception:           # noqa: BLE001
            log.exception("driving %s failed", inv_id)
    return done
