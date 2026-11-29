"""SQLAlchemy 2 engine + sessions on Supabase Postgres (psycopg 3).

The engine is created lazily on first use, so the API starts and serves fixtures with no DATABASE_URL.
The schema belongs to supabase/migrations/00xx_*.sql (applied by scripts/apply_migrations.py); nothing here creates tables.
"""
import logging
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

log = logging.getLogger("vayunetra.db")


class Base(DeclarativeBase):
    pass


_engine: Engine | None = None
SessionLocal = sessionmaker(autoflush=False, expire_on_commit=False)


def sqlalchemy_url(url: str) -> str:
    """postgres:// and postgresql:// -> postgresql+psycopg:// (SQLAlchemy needs the driver name)."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def libpq_url(url: str) -> str:
    """The plain form psycopg.connect takes."""
    for prefix in ("postgresql+psycopg://", "postgres+psycopg://"):
        if url.startswith(prefix):
            return "postgresql://" + url[len(prefix):]
    return url


def configured() -> bool:
    return bool(get_settings().database_url)


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        url = get_settings().database_url
        if not url:
            raise RuntimeError("DATABASE_URL is not set (fixtures mode runs without a database)")
        # Supabase's pooler closes idle connections; pre-ping avoids stale ones. prepare_threshold=None keeps
        # psycopg compatible with the transaction pooler too.
        # Serverless: many small instances share the pooler's connection limit.
        pool = {"pool_size": 1, "max_overflow": 2, "pool_recycle": 120} if get_settings().serverless else             {"pool_size": 5, "max_overflow": 5}
        _engine = create_engine(sqlalchemy_url(url), pool_pre_ping=True, connect_args={"prepare_threshold": None},
                                **pool)
        SessionLocal.configure(bind=_engine)
    return _engine


def init_engine(url: str) -> Engine:
    """Rebind to another database (tests)."""
    global _engine
    _engine = create_engine(sqlalchemy_url(url), pool_pre_ping=True)
    SessionLocal.configure(bind=_engine)
    return _engine


def ping() -> bool:
    if not configured():
        return False
    try:
        with get_engine().connect() as c:
            c.execute(text("select 1"))
        return True
    except Exception as e:  # never leak the URL
        log.warning("database ping failed: %s", type(e).__name__)
        return False


def get_db() -> Iterator[Session]:
    """FastAPI dependency."""
    get_engine()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    get_engine()
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
