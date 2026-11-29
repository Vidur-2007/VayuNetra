"""/api/stream — Server-Sent Events from the in-process bus (master §8.1).

Events: `pollution_event` (PollutionEvent), `naqi_updated`, `replay_tick` (ReplayState). Each message is
    id: <n>\\nevent: <name>\\ndata: <json>\\n\\n
with a `: heartbeat` comment every SSE_HEARTBEAT_S seconds (default 15) so proxies keep the connection open.
"""
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ..core.config import get_settings
from ..core.events import Event, EventBus, bus

router = APIRouter(prefix="/api", tags=["stream"])


def jsonable(data: Any) -> Any:
    if isinstance(data, BaseModel):
        return data.model_dump(mode="json", exclude_none=True)
    if isinstance(data, (list, tuple)):
        return [jsonable(d) for d in data]
    if isinstance(data, dict):
        return {k: jsonable(v) for k, v in data.items()}
    return data


def format_sse(ev: Event, seq: int) -> str:
    return f"id: {seq}\nevent: {ev.name}\ndata: {json.dumps(jsonable(ev.data), separators=(',', ':'))}\n\n"


async def sse_messages(is_disconnected: Callable[[], Awaitable[bool]], heartbeat_s: float,
                       event_bus: EventBus = bus) -> AsyncIterator[str]:
    async with event_bus.subscribe() as sub:
        yield "retry: 5000\n: connected\n\n"
        seq = 0
        while not await is_disconnected():
            ev = await sub.get(timeout=heartbeat_s)
            if ev is None:
                yield ": heartbeat\n\n"
                continue
            seq += 1
            yield format_sse(ev, seq)


async def serverless_messages(is_disconnected: Callable[[], Awaitable[bool]], heartbeat_s: float, max_s: float,
                              event_bus: EventBus = bus) -> AsyncIterator[str]:
    """Serverless: events from other instances (a refresh, a replay step) arrive by re-checking the shared state
    every few seconds (serverless.sync emits what changed on this instance's bus). Ends after `max_s`, before the
    function time limit; EventSource reconnects on its own (`retry`)."""
    import asyncio

    from starlette.concurrency import run_in_threadpool

    from .. import serverless
    loop = asyncio.get_running_loop()
    t0 = last_beat = loop.time()
    async with event_bus.subscribe() as sub:
        yield "retry: 3000\n: connected\n\n"
        seq = 0
        while loop.time() - t0 < max_s and not await is_disconnected():
            ev = await sub.get(timeout=3.0)
            if ev is None:
                await run_in_threadpool(serverless.sync)
                if loop.time() - last_beat >= heartbeat_s:
                    yield ": heartbeat\n\n"
                    last_beat = loop.time()
                continue
            seq += 1
            yield format_sse(ev, seq)


@router.get("/stream", response_class=StreamingResponse,
            responses={200: {"content": {"text/event-stream": {}},
                             "description": "SSE: pollution_event, naqi_updated, replay_tick"}})
async def stream(request: Request) -> StreamingResponse:
    s = get_settings()
    if s.serverless:
        return StreamingResponse(serverless_messages(request.is_disconnected, s.sse_heartbeat_s, s.sse_max_s),
                                 media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"})
    return StreamingResponse(sse_messages(request.is_disconnected, get_settings().sse_heartbeat_s),
                             media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"})
