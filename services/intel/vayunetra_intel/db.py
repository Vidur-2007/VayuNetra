"""SQLAlchemy 2 engine for B's tables (master §9.1, migrations 10xx).

- Postgres (Supabase): schema comes only from supabase/migrations/1001_intel.sql; nothing is created here.
- SQLite (default, offline/dev/tests): the subset of tables the code uses is created from `metadata`.
B's tables reference A's rows by text id only — never a cross-part foreign key.
"""
from __future__ import annotations

import logging
from contextlib import contextmanager

from sqlalchemy import (
    JSON, Boolean, Column, DateTime, Float, Integer, MetaData, String, Table, Text, create_engine, func, inspect,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .config import LOCAL_DIR, get_settings

log = logging.getLogger("vayunetra.intel.db")
metadata = MetaData()

# Tables used by the code so far (mirrors 1001_intel.sql; more are added as tasks land).
ai_calls = Table(
    "ai_calls", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("task", String(64), nullable=False),
    Column("provider", String(32), nullable=False),
    Column("model", String(128)),
    Column("latency_ms", Integer, nullable=False, default=0),
    Column("ok", Boolean, nullable=False),
    Column("fallback_used", Boolean, nullable=False, default=False),
    Column("cached", Boolean, nullable=False, default=False),
    Column("error_code", String(64)),
    Column("created_at", DateTime(timezone=True), server_default=func.now()),
)

ai_cache = Table(
    "ai_cache", metadata,
    Column("key", String(64), primary_key=True),
    Column("task", String(64), nullable=False),
    Column("provider", String(32), nullable=False),
    Column("response", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("expires_at", DateTime(timezone=True)),
)

agent_steps = Table(
    "agent_steps", metadata,
    Column("investigation_id", String(80), primary_key=True),
    Column("seq", Integer, primary_key=True),
    Column("agent", String(40), nullable=False),
    Column("kind", String(40), nullable=False),
    Column("tool", String(60)),
    Column("input", JSON),
    Column("output", JSON),
    Column("ms", Float),
    Column("ok", Boolean),
    Column("at", DateTime(timezone=True), nullable=False),
)

intel_metrics = Table(
    "intel_metrics", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("model", String(64), nullable=False),
    Column("version", String(32), nullable=False),
    Column("metric", String(64), nullable=False),
    Column("horizon_h", Float),
    Column("value", Float, nullable=False),
    Column("baseline_name", String(64)),
    Column("baseline_value", Float),
    Column("split", String(32), nullable=False),
    Column("computed_at", DateTime(timezone=True), nullable=False),
    Column("detail", Text),
)

_engine: Engine | None = None
_Session = sessionmaker(autoflush=False, expire_on_commit=False)


def _normalise(url: str) -> str:
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def init_engine(url: str | None = None) -> Engine:
    """(Re)bind the engine. Called lazily; tests call it with a temp SQLite URL."""
    global _engine
    url = _normalise(url or get_settings().database_url)
    kw: dict = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        LOCAL_DIR.mkdir(parents=True, exist_ok=True)
        kw["connect_args"] = {"check_same_thread": False}
    _engine = create_engine(url, **kw)
    _Session.configure(bind=_engine)
    if _engine.dialect.name == "sqlite":
        metadata.create_all(_engine)
    else:
        missing = sorted(set(metadata.tables) - set(inspect(_engine).get_table_names()))
        if missing:
            log.error("database is missing tables %s: apply supabase/migrations/1001_intel.sql", missing)
    return _engine


def engine() -> Engine:
    return _engine or init_engine()


@contextmanager
def session_scope():
    engine()
    db: Session = _Session()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
