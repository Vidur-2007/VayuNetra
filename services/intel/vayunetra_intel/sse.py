"""Server-sent events: wire format + a thread-safe in-process broadcaster for /api/intel/stream.

Wire format (documented in docs/contract-notes/B.md):
- multi-type streams (/api/intel/stream) use named events: `event: incident_opened` + `data: <json>`;
- single-type streams (/api/investigations/{id}/stream, /api/assistant/ask) use unnamed `data:` messages, with
  `id: <seq>` on agent steps so EventSource resumes via Last-Event-ID;
- heartbeat every SSE_HEARTBEAT_S (15 s) as an SSE comment line `: heartbeat`.
"""
from __future__ import annotations

import asyncio
import json
import threading
from typing import Any

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"}


def format_event(data: Any, event: str | None = None, id: int | str | None = None) -> str:
    lines = []
    if id is not None:
        lines.append(f"id: {id}")
    if event:
        lines.append(f"event: {event}")
    payload = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    lines += [f"data: {line}" for line in payload.split("\n")]
    return "\n".join(lines) + "\n\n"


HEARTBEAT = ": heartbeat\n\n"


class Broadcaster:
    """Fan-out of (event, data) to every subscriber queue. `publish` is safe from any thread."""

    def __init__(self) -> None:
        self._subs: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = set()
        self._lock = threading.Lock()

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=500)
        with self._lock:
            self._subs.add((asyncio.get_running_loop(), q))
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        with self._lock:
            self._subs = {s for s in self._subs if s[1] is not q}

    def publish(self, event: str, data: Any) -> None:
        with self._lock:
            subs = list(self._subs)
        for loop, q in subs:
            try:
                loop.call_soon_threadsafe(_put, q, (event, data))
            except RuntimeError:          # loop closed
                self.unsubscribe(q)

    @property
    def subscribers(self) -> int:
        return len(self._subs)


def _put(q: asyncio.Queue, item) -> None:
    if q.full():
        try:
            q.get_nowait()                # drop the oldest rather than block the producer
        except asyncio.QueueEmpty:
            pass
    q.put_nowait(item)


intel_bus = Broadcaster()
