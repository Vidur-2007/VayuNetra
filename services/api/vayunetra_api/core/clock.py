"""Virtual clock. Real UTC time normally; during replay "now" is the replay clock, so every engine and endpoint
sees the episode's hour instead of the wall clock. All datetimes are timezone-aware UTC."""
import threading
from datetime import datetime, timedelta, timezone

_lock = threading.Lock()
_virtual: datetime | None = None


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def now() -> datetime:
    with _lock:
        return _virtual if _virtual is not None else datetime.now(timezone.utc)


def is_virtual() -> bool:
    with _lock:
        return _virtual is not None


def set_virtual(dt: datetime) -> datetime:
    global _virtual
    with _lock:
        _virtual = _utc(dt)
        return _virtual


def advance(hours: float) -> datetime:
    global _virtual
    with _lock:
        if _virtual is None:
            raise RuntimeError("clock is not virtual; start a replay first")
        _virtual = _virtual + timedelta(hours=hours)
        return _virtual


def clear() -> None:
    global _virtual
    with _lock:
        _virtual = None


def iso(dt: datetime | None) -> str | None:
    """ISO 8601 UTC with a Z suffix, second precision: 2026-11-28T06:30:00Z."""
    if dt is None:
        return None
    return _utc(dt).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(s: str) -> datetime:
    return _utc(datetime.fromisoformat(s.replace("Z", "+00:00")))
