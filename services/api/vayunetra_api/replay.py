"""A6 replay: the virtual clock jumps to an episode's start and advances on /api/replay/step.

start  loads data/replay/<episode>.json.gz (built by scripts/build_replay.py) into a fresh replay store, sets the
       clock to the episode start and runs the pipeline over the 72 h baseline (simulated sensors, health, NAQI).
step   advances the clock; the pipeline processes each new hour (anomalies, hotspots) and emits SSE events.
stop   discards the replay store; the live store is served again.
Every replay row carries origin='replay', provider='replay:<episode>', the original provider in lineage, and
is_simulated=true for synthetic data. Queries never see data after the virtual clock.

Serverless: the replay is one shared demo. start/step/stop publish {active, episode_id, clock, step_h}
(serverless.publish_replay) and every other instance rebuilds the same state from the bundled episode file
(apply_shared) — deterministic, because the pipeline processes every hour up to the clock.
"""
from __future__ import annotations

import gzip
import json
import logging
import threading
from datetime import datetime
from functools import lru_cache
from typing import Literal

from . import geodata, persist, pipeline, store
from . import provenance as pv
from . import schemas as s
from .core import clock, events
from .core.config import REPLAY_DIR
from .core.errors import ApiException, not_found
from .store import Cell, GridValue, StationMeta, Store

log = logging.getLogger("vayunetra.replay")


class ReplayEpisode(s.Contract):
    id: str
    name: str
    kind: Literal["history", "synthetic"]
    start_at: str
    end_at: str
    step_h: float
    note: str


_lock = threading.RLock()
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


def dataset_path(episode_id: str):
    return REPLAY_DIR / f"{episode_id}.json.gz"


def built(episode_id: str) -> bool:
    return dataset_path(episode_id).exists()


@lru_cache(maxsize=4)
def _read(episode_id: str) -> dict:
    return json.loads(gzip.decompress(dataset_path(episode_id).read_bytes()).decode("utf-8"))


def load(ep: ReplayEpisode) -> Store:
    """Fresh replay store from the episode dataset; every row relabelled origin='replay'."""
    doc = _read(ep.id)
    st = Store(f"replay:{ep.id}", replay_episode=ep.id)
    prov_id = f"replay:{ep.id}"
    synthetic = ep.kind == "synthetic"
    for m in doc["stations"]:
        st.upsert_station(StationMeta(id=m["id"], name=m["name"], lat=m["lat"], lng=m["lng"],
                                      ward_id=geodata.ward_for_point(m["lat"], m["lng"]) or geodata.nearest_ward(m["lat"], m["lng"])[0],
                                      kind=m["kind"], provider=m["provider"], is_simulated=m["is_simulated"]))
        lineage = [f"observed:{m['provider']}" if not m["is_simulated"] else f"simulated:{m['provider']}"] + \
                  [x for x in m.get("lineage", []) if x]
        for pol, rows in doc["readings"].get(m["id"], {}).items():
            unit = "mg/m3" if pol == "co" else "ug/m3"
            for t, v in rows:
                st.add_reading(s.Reading(station_id=m["id"], pollutant=pol, value=v, unit=unit, provenance=pv.make(
                    "replay", prov_id, "station", observed_at=t, averaging_period="1h",
                    quality_score=0.9 if m["kind"] == "reference" else 0.6, lineage=lineage,
                    is_simulated=m["is_simulated"] or False)))
    wvars = doc["weather_vars"]
    for cid, c in doc["weather"].items():
        cell = Cell(cid, c["lat"], c["lng"])
        for row in c["rows"]:
            vals = dict(zip(wvars, row[1:]))
            t = clock.parse(row[0])
            st.add_weather(cell, t, s.Weather(
                temp_c=vals["temperature_2m"], rh=vals["relative_humidity_2m"], wind_speed_ms=vals["wind_speed_10m"],
                wind_dir_deg=vals["wind_direction_10m"] % 360, pressure_hpa=vals.get("surface_pressure"),
                blh_m=vals.get("boundary_layer_height"), precip_mm=vals.get("precipitation"),
                provenance=pv.make("replay", prov_id, "grid-11km", observed_at=t, averaging_period="1h",
                                   lineage=["modelled:open-meteo-weather", "ERA5 archive", f"cell:{cid}"])))
    from .ingest.openmeteo import AQ_UNITS, POLLUTANT_VARS
    for cid, c in doc["cams"].items():
        cell = Cell(cid, c["lat"], c["lng"])
        sid = f"cams-{cid}"
        st.upsert_station(StationMeta(id=sid, name=f"CAMS grid {c['lat']:.2f}N {c['lng']:.2f}E", lat=c["lat"], lng=c["lng"],
                                      ward_id=geodata.nearest_ward(c["lat"], c["lng"])[0], kind="grid",
                                      provider="open-meteo-cams", is_simulated=False))
        for var, rows in c["vars"].items():
            for t, v in rows:
                p = pv.make("replay", prov_id, "grid-0.4deg", observed_at=t, averaging_period="1h",
                            lineage=["modelled:open-meteo-cams", f"cell:{cid}"])
                st.add_cams(cell, var, clock.parse(t), GridValue(v, AQ_UNITS[var], p))
                if var in POLLUTANT_VARS:
                    st.add_reading(s.Reading(station_id=sid, pollutant=var, value=v, unit=AQ_UNITS[var], provenance=p))
    st.status["replay"] = s.SourceStatus(provider=prov_id, last_success=doc["built_at"], is_simulated=synthetic,
                                         licence="; ".join(f"{x['provider']}: {x['licence']}" for x in doc["sources"]), ok=True)
    return st


def state() -> s.ReplayState:
    with _lock:
        if _episode is None:
            return s.ReplayState(active=False)
        return s.ReplayState(active=True, episode_id=_episode.id, clock=clock.iso(clock.now()), step_h=_step_h)


def _tick() -> s.ReplayState:
    st = state()
    persist.submit("replay_state", [{"active": st.active, "episode_id": st.episode_id, "clock": st.clock, "step_h": st.step_h}])
    from .core.config import get_settings
    if get_settings().serverless:
        from . import serverless
        serverless.publish_replay(st)
    events.emit("replay_tick", st)
    return st


def apply_shared(target: s.ReplayState) -> bool:
    """Serverless: bring this instance's replay to the shared state (callers mute event handlers: the instance that
    stepped already handled the events). Returns True when anything changed."""
    global _episode, _step_h
    with _lock:
        if not target.active:
            if _episode is None:
                return False
            _episode, _step_h = None, None
            store.set_replay(None)
            clock.clear()
            return True
        t = clock.parse(target.clock)
        if _episode is not None and _episode.id == target.episode_id and clock.now() <= t:
            _step_h = target.step_h
            if clock.now() == t:
                return False
            clock.set_virtual(t)
            pipeline.process(store.current(), t)
            return True
        ep = get_episode(target.episode_id)
        st = load(ep)
        t0 = clock.parse(ep.start_at)
        clock.set_virtual(t0)
        store.set_replay(st)
        _episode, _step_h = ep, target.step_h
        pipeline.process(st, t0, detect_from=t0)
        if t > t0:
            clock.set_virtual(t)
            pipeline.process(st, t)
        return True


def start(episode_id: str) -> s.ReplayState:
    global _episode, _step_h
    ep = get_episode(episode_id)
    if not built(ep.id):
        raise ApiException(409, "episode_not_built",
                           f"Replay data for {ep.id} has not been built yet (scripts/build_replay.py).",
                           {"episode_id": ep.id})
    with _lock:
        st = load(ep)
        t0 = clock.parse(ep.start_at)
        clock.set_virtual(t0)
        store.set_replay(st)
        _episode, _step_h = ep, ep.step_h
        pipeline.process(st, t0, detect_from=t0)
    log.info("replay %s started at %s", ep.id, ep.start_at)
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
        pipeline.process(store.current(), clock.now())
    return _tick()


def stop() -> s.ReplayState:
    global _episode, _step_h
    with _lock:
        _episode, _step_h = None, None
        store.set_replay(None)
        clock.clear()
    return _tick()


def reset() -> None:
    """Tests only: stop without emitting."""
    global _episode, _step_h
    with _lock:
        _episode, _step_h = None, None
        store.set_replay(None)
        clock.clear()
