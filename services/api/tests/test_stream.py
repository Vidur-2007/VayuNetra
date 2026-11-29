"""A8: /api/stream carries pollution_event, naqi_updated and replay_tick from the pipeline; /api/events/recent."""
import asyncio
import json

from vayunetra_api import replay, schemas as s
from vayunetra_api.backends import FixtureBackend, LiveBackend, set_backend
from vayunetra_api.core.events import bus
from vayunetra_api.routers.stream import sse_messages


def _parse(msg: str) -> tuple[str, dict]:
    lines = dict(line.split(": ", 1) for line in msg.strip().split("\n") if not line.startswith(":") and ": " in line)
    return lines.get("event", ""), json.loads(lines["data"]) if "data" in lines else {}


def test_replay_drives_all_three_event_types_through_sse():
    """Subscribe like an SSE client, run a replay, and read the framed messages."""
    async def run():
        disconnected = False

        async def is_disc():
            return disconnected

        gen = sse_messages(is_disc, heartbeat_s=0.2, event_bus=bus)
        await gen.__anext__()                                   # retry/connected preamble
        loop = asyncio.get_running_loop()

        def drive():
            replay.start("construction_synthetic")
            for _ in range(6):
                replay.step(1)
            replay.stop()
        await loop.run_in_executor(None, drive)
        got = []
        while True:
            msg = await asyncio.wait_for(gen.__anext__(), 5)
            if msg.startswith(": heartbeat"):
                break
            got.append(_parse(msg))
        disconnected = True
        return got

    try:
        got = asyncio.run(run())
    finally:
        replay.reset()
    kinds = [k for k, _ in got]
    assert kinds.count("replay_tick") == 8 and kinds.count("naqi_updated") == 7 and kinds.count("pollution_event") == 1
    ev = next(d for k, d in got if k == "pollution_event")
    s.PollutionEvent.model_validate(ev)
    assert ev["is_replay"] is True
    nu = next(d for k, d in got if k == "naqi_updated")
    assert len(nu["wards"]) == 144 and nu["at"].endswith("Z")
    s.WardNaqi.model_validate(nu["wards"][0])
    assert nu["wards"][0]["naqi"]["provenance"]["origin"] == "replay"
    assert got[-1] == ("replay_tick", {"active": False})
    i = kinds.index("pollution_event")
    assert kinds[i + 1] == "naqi_updated"   # the hour's event goes out before that hour's NAQI refresh


def test_events_recent_live(client):
    set_backend(LiveBackend())
    try:
        client.post("/api/replay/start", json={"episode_id": "construction_synthetic"})
        assert client.get("/api/events/recent?hours=24").json() == []
        for _ in range(6):
            client.post("/api/replay/step", json={"hours": 1})
        recent = client.get("/api/events/recent?hours=24").json()
        assert len(recent) == 1 and recent[0]["is_replay"]
        assert recent[0]["detected_at"] == "2026-11-10T04:00:00Z"
        assert client.get("/api/events/recent?hours=1").json() == []   # clock 06:30: the 04:00 event is older than 1 h
    finally:
        client.post("/api/replay/stop")
        set_backend(FixtureBackend())
