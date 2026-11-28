"""Replay mode: the virtual clock jumps to an episode's start and advances hour by hour on /api/replay/step.

P0 drives the clock and emits `replay_tick`; A6 adds the episode readings (data/replay/<episode_id>/) and A7
turns them into the `pollution_event`. State is in-process; A6 persists it to the `replay_state` table.
"""
import json
import threading
from datetime import datetime
from functools import lru_cache
from typing import Literal

from . import schemas as s
from .core import clock, events
from .core.config import REPLAY_DIR
from .core.errors import ApiException, not_found


class ReplayEpisode(s.Contract):
    id: str
    name: str
    kind: Literal["history", "synthetic"]
    start_at: str
    end_at: str
    step_h: float
    note: str


_lock = threading.Lock()
_episode: ReplayEpisode | None = None
_step_h: float | None = None


@lru_cache(maxsize=1)
def episodes() -> tuple[ReplayEpisode, ...]:
    raw = json.loads((REPLAY_DIR / "episodes.json").read_text(encoding="utf-8"))
    return tuple(ReplayEpisode.model_validate(e) for e in raw)


def get_episode(episode_id: str) -> ReplayEpisode:
    for e in episodes():
        if e.id == episode_id:
            return e
    raise not_found(f"replay episode {episode_id!r}", {"available": [e.id for e in episodes()]})


def state() -> s.ReplayState:
    with _lock:
        if _episode is None:
            return s.ReplayState(active=False)
        return s.ReplayState(active=True, episode_id=_episode.id, clock=clock.iso(clock.now()), step_h=_step_h)


def _tick() -> s.ReplayState:
    st = state()
    events.emit("replay_tick", st)
    return st


def start(episode_id: str) -> s.ReplayState:
    global _episode, _step_h
    ep = get_episode(episode_id)
    with _lock:
        _episode, _step_h = ep, ep.step_h
        clock.set_virtual(clock.parse(ep.start_at))
    return _tick()


def step(hours: float) -> s.ReplayState:
    """Advance the virtual clock; stops at the episode's end (stays active until /stop)."""
    global _step_h
    with _lock:
        if _episode is None:
            raise ApiException(409, "replay_inactive", "No replay is running. POST /api/replay/start first.")
        end: datetime = clock.parse(_episode.end_at)
        if clock.advance(hours) > end:
            clock.set_virtual(end)
        _step_h = hours
    return _tick()


def stop() -> s.ReplayState:
    global _episode, _step_h
    with _lock:
        _episode, _step_h = None, None
        clock.clear()
    return _tick()


def reset() -> None:
    """Tests only: stop without emitting."""
    global _episode, _step_h
    with _lock:
        _episode, _step_h = None, None
        clock.clear()
