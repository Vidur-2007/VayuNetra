"""A0.1 core: virtual clock, event bus (emit/on + async subscribers), SSE framing."""
import asyncio
import json
import threading
from datetime import datetime, timezone

import pytest

from vayunetra_api import schemas as s
from vayunetra_api.core import clock
from vayunetra_api.core.events import Event, EventBus
from vayunetra_api.routers.stream import format_sse, sse_messages


def test_clock_virtual_cycle():
    assert not clock.is_virtual()
    real = clock.now()
    assert real.tzinfo is not None and abs((datetime.now(timezone.utc) - real).total_seconds()) < 5
    clock.set_virtual(datetime(2025, 10, 20, 6, 30))  # naive = UTC
    assert clock.iso(clock.now()) == "2025-10-20T06:30:00Z"
    clock.advance(1.5)
    assert clock.iso(clock.now()) == "2025-10-20T08:00:00Z"
    clock.clear()
    assert not clock.is_virtual()
    with pytest.raises(RuntimeError):
        clock.advance(1)


def test_clock_parse_iso_roundtrip():
    assert clock.iso(clock.parse("2026-11-28T06:30:00Z")) == "2026-11-28T06:30:00Z"
    assert clock.iso(clock.parse("2026-11-28T12:00:00+05:30")) == "2026-11-28T06:30:00Z"
    assert clock.iso(None) is None


def test_bus_handlers_isolated_and_removable():
    bus = EventBus()
    got = []

    def bad(_):
        raise ValueError("boom")

    bus.on("pollution_event", bad)
    off = bus.on("pollution_event", got.append)
    bus.emit("pollution_event", {"id": 1})
    bus.emit("other", {"id": 2})
    off()
    bus.emit("pollution_event", {"id": 3})
    assert got == [{"id": 1}]


def test_bus_delivers_to_async_subscriber_from_another_thread():
    bus = EventBus()

    async def run():
        async with bus.subscribe() as sub:
            assert bus.subscriber_count == 1
            t = threading.Thread(target=bus.emit, args=("replay_tick", {"active": True}))
            t.start()
            t.join()
            ev = await sub.get(timeout=2)
            assert ev == Event("replay_tick", {"active": True})
            assert await sub.get(timeout=0.05) is None
        assert bus.subscriber_count == 0

    asyncio.run(run())


def test_slow_subscriber_drops_oldest():
    bus = EventBus()

    async def run():
        async with bus.subscribe(maxsize=2) as sub:
            for i in range(4):
                bus.emit("naqi_updated", i)
            await asyncio.sleep(0.01)
            assert [(await sub.get(0.1)).data for _ in range(2)] == [2, 3]

    asyncio.run(run())


def test_format_sse_dumps_models_without_nulls():
    msg = format_sse(Event("replay_tick", s.ReplayState(active=False)), 7)
    assert msg == 'id: 7\nevent: replay_tick\ndata: {"active":false}\n\n'


def test_sse_stream_yields_events_and_heartbeats():
    bus = EventBus()
    ev = s.PollutionEvent(id="e1", ward_id="W-KKP-03", lat=17.45, lng=78.43, pollutant="pm25", value=182, baseline=61,
                          z=4.6, detected_at="2026-11-28T04:30:00Z", station_ids=["st-sanathnagar"], severity="severe",
                          is_replay=False)

    async def run():
        disconnected = False

        async def is_disc():
            return disconnected

        gen = sse_messages(is_disc, heartbeat_s=0.05, event_bus=bus)
        assert (await gen.__anext__()).startswith("retry: 5000")
        assert await gen.__anext__() == ": heartbeat\n\n"
        bus.emit("pollution_event", ev)
        msg = await gen.__anext__()
        lines = msg.strip().split("\n")
        assert lines[0] == "id: 1" and lines[1] == "event: pollution_event"
        assert json.loads(lines[2][len("data: "):])["id"] == "e1"
        disconnected = True
        with pytest.raises(StopAsyncIteration):
            await gen.__anext__()
            await gen.__anext__()
        assert bus.subscriber_count == 0

    asyncio.run(run())


def test_db_is_lazy_and_optional():
    from vayunetra_api.core import db
    assert db.configured() is False and db.ping() is False
    with pytest.raises(RuntimeError):
        db.get_engine()
    assert db.sqlalchemy_url("postgresql://u:p@h:5432/d") == "postgresql+psycopg://u:p@h:5432/d"
    assert db.libpq_url("postgresql+psycopg://u:p@h/d") == "postgresql://u:p@h/d"
