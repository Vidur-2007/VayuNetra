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
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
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

# ---------- incidents / investigations / evidence / hypotheses (B6) — same names and columns as 1001_intel.sql
TextList = JSON().with_variant(ARRAY(Text), "postgresql")
Doc = JSON().with_variant(JSONB(), "postgresql")
TS = DateTime(timezone=True)

incidents = Table(
    "incidents", metadata,
    Column("id", Text, primary_key=True),
    Column("kind", Text, nullable=False), Column("ward_id", Text, nullable=False),
    Column("lat", Float, nullable=False), Column("lng", Float, nullable=False),
    Column("pollutant", Text, nullable=False), Column("peak_value", Float, nullable=False),
    Column("detected_at", TS, nullable=False), Column("status", Text, nullable=False),
    Column("severity", Text, nullable=False), Column("is_replay", Boolean, nullable=False),
    Column("investigation_id", Text), Column("summary", Text),
    Column("event_ids", TextList), Column("dismiss_reason", Text),
    Column("updated_at", TS),
)

investigations = Table(
    "investigations", metadata,
    Column("id", Text, primary_key=True),
    Column("incident_id", Text, nullable=False), Column("status", Text, nullable=False),
    Column("thread_id", Text), Column("forecast", Doc), Column("episode", Doc),
    Column("verifier_loops", Integer, default=0), Column("error", Text),
    Column("started_at", TS), Column("finished_at", TS),
)

evidence = Table(
    "evidence", metadata,
    Column("investigation_id", Text, primary_key=True), Column("id", Text, primary_key=True),
    Column("kind", Text, nullable=False), Column("summary", Text, nullable=False),
    Column("value", Float), Column("unit", Text),
    Column("supports", TextList), Column("contradicts", TextList),
    Column("lat", Float), Column("lng", Float),
    Column("origin", Text, nullable=False), Column("provider", Text, nullable=False),
    Column("is_simulated", Boolean, nullable=False), Column("observed_at", TS), Column("generated_at", TS),
    Column("resolution", Text, nullable=False), Column("averaging_period", Text), Column("quality_score", Float),
    Column("unc_kind", Text), Column("unc_low", Float), Column("unc_high", Float), Column("unc_level", Text),
    Column("unc_note", Text), Column("lineage", Doc), Column("stale", Boolean),
)

hypotheses = Table(
    "hypotheses", metadata,
    Column("investigation_id", Text, primary_key=True), Column("source", Text, primary_key=True),
    Column("rank", Integer, nullable=False),
    Column("contribution_low", Float, nullable=False), Column("contribution_high", Float, nullable=False),
    Column("strength", Text, nullable=False),
    Column("evidence_for", TextList), Column("evidence_against", TextList), Column("missing", TextList),
    Column("explanation", Text), Column("classifier_prob", Float), Column("evidence_score", Float),
    Column("shap_top", Doc),
)

portfolios = Table(
    "portfolios", metadata,
    Column("id", Text, primary_key=True), Column("incident_id", Text, nullable=False),
    Column("investigation_id", Text), Column("budget_inr", Float, nullable=False),
    Column("objective", Text, nullable=False), Column("actions", TextList, nullable=False),
    Column("total_cost_inr", Float, nullable=False), Column("scenario", Doc, nullable=False),
    Column("method", Text, nullable=False), Column("greedy_comparison", Doc),
    Column("approved_at", TS), Column("approval_note", Text),
)

assignments = Table(
    "assignments", metadata,
    Column("id", Text, primary_key=True), Column("incident_id", Text, nullable=False),
    Column("portfolio_id", Text), Column("action_id", Text, nullable=False), Column("department", Text, nullable=False),
    Column("deadline", TS, nullable=False), Column("status", Text, nullable=False),
    Column("created_at", TS, server_default=func.now()),
)

push_subscriptions = Table(
    "push_subscriptions", metadata,
    Column("endpoint", Text, primary_key=True), Column("p256dh", Text), Column("auth", Text),
    Column("ward_id", Text), Column("lang", Text), Column("created_at", TS, server_default=func.now()),
)

citizen_reports = Table(
    "citizen_reports", metadata,
    Column("id", Text, primary_key=True), Column("kind", Text, nullable=False),
    Column("lat", Float, nullable=False), Column("lng", Float, nullable=False),
    Column("photo_url", Text), Column("photo_sha256", Text), Column("text", Text), Column("lang", Text, nullable=False),
    Column("created_at", TS, nullable=False), Column("status", Text, nullable=False), Column("incident_id", Text),
    Column("vision_label", Text), Column("vision_confidence", Float), Column("duplicate_of", Text),
    Column("consent", Boolean, nullable=False),
)

alerts = Table(          # 1001_intel.sql; citizen/authority alerts (approval-generated and POST /api/alerts)
    "alerts", metadata,
    Column("id", Text, primary_key=True), Column("audience", Text, nullable=False),
    Column("ward_id", Text, nullable=False), Column("kind", Text, nullable=False),
    Column("severity", Text, nullable=False), Column("message", Doc, nullable=False),
    Column("created_at", TS, nullable=False, server_default=func.now()), Column("incident_id", Text),
    Column("pushed_at", TS),
)

reports = Table(
    "reports", metadata,
    Column("id", Text, primary_key=True), Column("incident_id", Text, nullable=False),
    Column("investigation_id", Text), Column("markdown", Text, nullable=False),
    Column("citations", Doc, nullable=False), Column("alerts", Doc, nullable=False),
    Column("kind", Text, nullable=False, default="plan"), Column("created_at", TS, server_default=func.now()),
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
    else:
        # no server-side prepared statements: works on Supabase's session and transaction poolers alike
        kw["connect_args"] = {"prepare_threshold": None}
        if get_settings().serverless:      # many small instances share the pooler's connection limit
            kw.update(pool_size=1, max_overflow=2, pool_recycle=120)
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
