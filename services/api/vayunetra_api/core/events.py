"""In-process event bus.

    on("pollution_event", handler)   # sync handler(payload); B's inproc adapter registers here at integration
    emit("pollution_event", payload) # calls handlers, then fans out to every SSE subscriber

`subscribe()` gives an async iterator for one SSE client (/api/stream). emit() may be called from any thread
(scheduler, replay step, request handlers); delivery to subscribers is thread-safe via call_soon_threadsafe.
Event names in use (master §8.1): pollution_event, naqi_updated, replay_tick.

`with handlers_muted():` (serverless.py) delivers events to SSE subscribers only: an instance rebuilding shared state
another instance already processed must not call handlers again (B would open the incident twice).
"""
import asyncio
import logging
import threading
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

log = logging.getLogger("vayunetra.events")

Handler = Callable[[Any], None]
_local = threading.local()


@contextmanager
def handlers_muted() -> Iterator[None]:
    """In this thread, emit() skips handlers (SSE subscribers still get the events)."""
    prev = getattr(_local, "muted", False)
    _local.muted = True
    try:
        yield
    finally:
        _local.muted = prev


@dataclass(frozen=True)
class Event:
    name: str
    data: Any


class _Subscriber:
    def __init__(self, loop: asyncio.AbstractEventLoop, maxsize: int):
        self.loop = loop
        self.queue: asyncio.Queue[Event] = asyncio.Queue(maxsize=maxsize)

    def deliver(self, ev: Event) -> None:
        def put():
            if self.queue.full():           # slow client: drop the oldest event rather than block emitters
                self.queue.get_nowait()
            self.queue.put_nowait(ev)
        try:
            self.loop.call_soon_threadsafe(put)
        except RuntimeError:                # loop closed: subscriber is gone
            pass


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[Handler]] = defaultdict(list)
        self._subs: set[_Subscriber] = set()
        self._lock = threading.Lock()

    def on(self, name: str, handler: Handler) -> Callable[[], None]:
        with self._lock:
            self._handlers[name].append(handler)

        def off():
            with self._lock:
                if handler in self._handlers[name]:
                    self._handlers[name].remove(handler)
        return off

    def emit(self, name: str, data: Any) -> None:
        with self._lock:
            handlers = [] if getattr(_local, "muted", False) else list(self._handlers[name])
            subs = list(self._subs)
        for h in handlers:
            try:
                h(data)
            except Exception:               # one bad handler never stops the others or the emitter
                log.exception("handler for %s failed", name)
        ev = Event(name, data)
        for s in subs:
            s.deliver(ev)

    def subscribe(self, maxsize: int = 256) -> "_Subscription":
        return _Subscription(self, maxsize)

    def _add(self, s: _Subscriber) -> None:
        with self._lock:
            self._subs.add(s)

    def _remove(self, s: _Subscriber) -> None:
        with self._lock:
            self._subs.discard(s)

    @property
    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subs)

    def reset(self) -> None:
        """Tests only."""
        with self._lock:
            self._handlers.clear()
            self._subs.clear()


class _Subscription:
    """async with bus.subscribe() as sub: ev = await sub.get(timeout)"""

    def __init__(self, bus: EventBus, maxsize: int):
        self._bus, self._maxsize = bus, maxsize
        self._sub: _Subscriber | None = None

    async def __aenter__(self) -> "_Subscription":
        self._sub = _Subscriber(asyncio.get_running_loop(), self._maxsize)
        self._bus._add(self._sub)
        return self

    async def __aexit__(self, *exc) -> None:
        if self._sub:
            self._bus._remove(self._sub)

    async def get(self, timeout: float | None = None) -> Event | None:
        """Next event, or None after `timeout` seconds (used for SSE heartbeats)."""
        assert self._sub is not None
        try:
            return await asyncio.wait_for(self._sub.queue.get(), timeout)
        except asyncio.TimeoutError:
            return None


bus = EventBus()
on = bus.on
emit = bus.emit
