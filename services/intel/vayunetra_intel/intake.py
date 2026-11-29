"""Event intake (master §4.1, B5): a PollutionEvent opens or updates an incident and starts an investigation.

Three entry points, one handler (`on_pollution_event`):
- stub:   POST /api/intel/dev/inject-event
- http:   `StreamSubscriber` follows A's GET /api/stream (SSE `event: pollution_event`), reconnecting with backoff
          and resuming from Last-Event-ID; started by dev_app when PORTS_MODE=http
- inproc: A's event bus calls `vayunetra_intel.on_pollution_event` directly (integration I2)

Dedupe: an event id seen before is ignored; same ward + pollutant within 3 h updates the open incident.
"""
from __future__ import annotations

import json
import logging
import random
import threading
from collections import OrderedDict
from typing import Any, Iterable, Iterator

import httpx

from .config import get_settings
from .schemas import Incident, PollutionEvent

log = logging.getLogger("vayunetra.intel.intake")

_seen: "OrderedDict[str, str]" = OrderedDict()      # event id -> incident id (bounded)
_seen_lock = threading.Lock()
SEEN_MAX = 5000


def on_pollution_event(event: PollutionEvent | dict[str, Any]) -> Incident:
    from .store import store
    ev = event if isinstance(event, PollutionEvent) else PollutionEvent.model_validate(
        event.model_dump(mode="json") if hasattr(event, "model_dump") else event)
    with _seen_lock:
        known = _seen.get(ev.id)
    if known and known in store.incidents:
        log.info("pollution_event %s already handled (incident %s)", ev.id, known)
        return Incident.model_validate(store.incidents[known])
    inc, created = store.open_incident_for(ev.model_dump(mode="json"))
    with _seen_lock:
        _seen[ev.id] = inc["id"]
        while len(_seen) > SEEN_MAX:
            _seen.popitem(last=False)
    log.info("pollution_event %s -> incident %s (%s)", ev.id, inc["id"], "opened" if created else "updated")
    return Incident.model_validate(store.incidents[inc["id"]])


def reset_seen() -> None:
    with _seen_lock:
        _seen.clear()


# ---------- SSE client for A's /api/stream
def parse_sse(lines: Iterable[str]) -> Iterator[dict]:
    """Minimal SSE parser: yields {"id", "event", "data", "retry"} per message; comments are skipped."""
    msg: dict[str, Any] = {"data": []}
    for raw in lines:
        line = raw.rstrip("\r")
        if line == "":
            if msg["data"] or msg.get("event"):
                yield {"id": msg.get("id"), "event": msg.get("event", "message"), "data": "\n".join(msg["data"]),
                       "retry": msg.get("retry")}
            msg = {"data": []}
            continue
        if line.startswith(":"):
            continue
        field, _, value = line.partition(":")
        value = value[1:] if value.startswith(" ") else value
        if field == "data":
            msg["data"].append(value)
        elif field in ("id", "event"):
            msg[field] = value
        elif field == "retry" and value.isdigit():
            msg["retry"] = int(value)


class StreamSubscriber:
    """Follows A's SSE stream in a daemon thread and hands every pollution_event to on_pollution_event."""

    def __init__(self, base_url: str | None = None, client: httpx.Client | None = None):
        s = get_settings()
        self.url = f"{(base_url or s.data_api_url).rstrip('/')}/stream"
        self.client = client or httpx.Client(timeout=httpx.Timeout(10.0, read=60.0))
        self.last_event_id: str | None = None
        self.retry_s = 5.0
        self.handled = 0
        self.errors = 0
        self._stop = threading.Event()
        self.thread: threading.Thread | None = None

    def handle(self, msg: dict) -> Incident | None:
        if msg.get("id"):
            self.last_event_id = msg["id"]
        if msg.get("retry"):
            self.retry_s = msg["retry"] / 1000
        if msg["event"] != "pollution_event":
            return None
        try:
            inc = on_pollution_event(json.loads(msg["data"]))
            self.handled += 1
            return inc
        except Exception as e:           # noqa: BLE001 — one bad event must not kill the subscription
            self.errors += 1
            log.warning("bad pollution_event from A: %s", type(e).__name__)
            return None

    def run_once(self) -> None:
        """One connection: read until A closes it (tests use this directly)."""
        headers = {"Accept": "text/event-stream"}
        if self.last_event_id:
            headers["Last-Event-ID"] = self.last_event_id
        with self.client.stream("GET", self.url, headers=headers) as r:
            r.raise_for_status()
            for msg in parse_sse(r.iter_lines()):
                if self._stop.is_set():
                    return
                self.handle(msg)

    def _loop(self) -> None:
        backoff = 1.0
        while not self._stop.is_set():
            try:
                self.run_once()
                backoff = 1.0
            except Exception as e:       # noqa: BLE001
                log.info("A stream unavailable (%s); retrying in %.0f s", type(e).__name__, backoff)
            self._stop.wait(max(self.retry_s if backoff == 1.0 else 0, backoff) * (0.8 + 0.4 * random.random()))
            backoff = min(60.0, backoff * 2)

    def start(self) -> "StreamSubscriber":
        self.thread = threading.Thread(target=self._loop, daemon=True, name="a-stream-subscriber")
        self.thread.start()
        log.info("subscribed to A's event stream at %s", self.url)
        return self

    def stop(self) -> None:
        self._stop.set()
