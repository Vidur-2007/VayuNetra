"""Optional Langfuse tracing (B20, stretch) via the public ingestion API — no SDK dependency.

Enabled only with LANGFUSE_ENABLED=true + LANGFUSE_PUBLIC_KEY + LANGFUSE_SECRET_KEY (LANGFUSE_HOST defaults to
https://cloud.langfuse.com). One trace per investigation (id = investigation id), one event per agent step, one
generation per LLM call. By default only metadata is sent (task, provider, model, latency, ok, fallback, cached);
prompt/response text only with LANGFUSE_CAPTURE_IO=true, and it is PII-masked. Events are batched in a background
thread; failures are logged and dropped — tracing never affects a run.
"""
from __future__ import annotations

import logging
import queue
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx

from .ai.pii import mask_any
from .config import get_settings

log = logging.getLogger("vayunetra.intel.tracing")
_q: "queue.Queue[dict]" = queue.Queue(maxsize=5000)
_worker: threading.Thread | None = None
_lock = threading.Lock()
BATCH = 50


def enabled() -> bool:
    s = get_settings()
    return bool(s.langfuse_enabled and s.langfuse_public_key and s.langfuse_secret_key)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _put(kind: str, body: dict) -> None:
    if not enabled():
        return
    try:
        _q.put_nowait({"id": uuid.uuid4().hex, "type": kind, "timestamp": _now(), "body": body})
    except queue.Full:
        return
    _ensure_worker()


def trace(trace_id: str, name: str, metadata: dict | None = None) -> None:
    _put("trace-create", {"id": trace_id, "name": name, "metadata": metadata or {}, "timestamp": _now()})


def event(trace_id: str, name: str, metadata: dict | None = None) -> None:
    _put("event-create", {"id": uuid.uuid4().hex, "traceId": trace_id, "name": name, "startTime": _now(),
                          "metadata": metadata or {}})


def generation(task: str, provider: str, model: str | None, latency_ms: float, ok: bool, fallback: bool,
               cached: bool, trace_id: str | None = None, prompt: str | None = None, output: Any = None,
               error: str | None = None) -> None:
    body: dict[str, Any] = {"id": uuid.uuid4().hex, "name": task, "model": model, "startTime": _now(), "endTime": _now(),
                            "level": "DEFAULT" if ok else "WARNING",
                            "metadata": {"provider": provider, "latency_ms": int(latency_ms), "ok": ok,
                                         "fallback_used": fallback, "cached": cached, "error_code": error}}
    if trace_id:
        body["traceId"] = trace_id
    if get_settings().langfuse_capture_io:
        body["input"] = mask_any(prompt)
        body["output"] = mask_any(output)
    _put("generation-create", body)


def flush(timeout: float = 10.0) -> int:
    """Send everything queued now (tests, shutdown). Returns events sent."""
    batch = []
    while not _q.empty() and len(batch) < 1000:
        batch.append(_q.get_nowait())
    return _send(batch, timeout)


def _send(batch: list[dict], timeout: float = 10.0) -> int:
    if not batch:
        return 0
    s = get_settings()
    try:
        r = httpx.post(f"{s.langfuse_host.rstrip('/')}/api/public/ingestion", json={"batch": batch},
                       auth=(s.langfuse_public_key, s.langfuse_secret_key), timeout=timeout)
        if r.status_code >= 400:
            log.warning("langfuse ingestion returned %s", r.status_code)
            return 0
        return len(batch)
    except Exception as e:           # noqa: BLE001
        log.warning("langfuse ingestion failed: %s", type(e).__name__)
        return 0


def _run() -> None:
    while True:
        first = _q.get()
        batch = [first]
        while len(batch) < BATCH:
            try:
                batch.append(_q.get(timeout=2.0))
            except queue.Empty:
                break
        _send(batch)


def _ensure_worker() -> None:
    global _worker
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_run, daemon=True, name="langfuse")
            _worker.start()
