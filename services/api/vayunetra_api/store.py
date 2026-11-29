"""In-process data store the live API serves from (fast reads, works with no database).

Two instances: `live` (ingestion) and, while a replay runs, a fresh replay store loaded from data/replay/<episode>.
`current()` returns whichever is active. Queries never return data after `clock.now()`, so stepping a replay
reveals readings hour by hour. Rows are also written through to Postgres when DATABASE_URL is set (persist.py).
"""
from __future__ import annotations

import threading
from bisect import bisect_right
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from . import schemas as s
from .core import clock

RETENTION = timedelta(days=8)


def hour_floor(dt: datetime) -> datetime:
    return dt.replace(minute=0, second=0, microsecond=0)


@dataclass(frozen=True)
class StationMeta:
    id: str
    name: str
    lat: float
    lng: float
    ward_id: str
    kind: str                  # reference | lowcost | grid | simulated
    provider: str
    is_simulated: bool
    external_id: str | None = None
    health: str = "ok"
    health_reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class Cell:
    id: str
    lat: float
    lng: float


class TimeSeries:
    """Hourly values keyed by hour; values are any objects (Reading, Weather, GridValue)."""

    def __init__(self) -> None:
        self._t: list[datetime] = []
        self._v: list = []

    def put(self, t: datetime, v) -> None:
        t = hour_floor(t)
        i = bisect_right(self._t, t)
        if i and self._t[i - 1] == t:
            self._v[i - 1] = v
        else:
            self._t.insert(i, t)
            self._v.insert(i, v)

    def window(self, since: datetime | None, until: datetime) -> list[tuple[datetime, object]]:
        """(t, v) with since < t <= until, oldest first."""
        hi = bisect_right(self._t, until)
        lo = 0 if since is None else bisect_right(self._t, since)
        return list(zip(self._t[lo:hi], self._v[lo:hi]))

    def at_or_before(self, t: datetime, max_age: timedelta | None = None):
        i = bisect_right(self._t, t)
        if not i:
            return None
        if max_age is not None and t - self._t[i - 1] > max_age:
            return None
        return self._t[i - 1], self._v[i - 1]

    def nearest(self, t: datetime):
        if not self._t:
            return None
        i = bisect_right(self._t, t)
        cands = [j for j in (i - 1, i) if 0 <= j < len(self._t)]
        j = min(cands, key=lambda j: abs((self._t[j] - t).total_seconds()))
        return self._t[j], self._v[j]

    def last_time(self) -> datetime | None:
        return self._t[-1] if self._t else None

    def prune(self, before: datetime) -> None:
        i = bisect_right(self._t, before)
        del self._t[:i]
        del self._v[:i]

    def __len__(self) -> int:
        return len(self._t)


@dataclass
class GridValue:
    value: float
    unit: str
    provenance: s.Provenance


@dataclass
class Store:
    name: str
    replay_episode: str | None = None
    lock: threading.RLock = field(default_factory=threading.RLock)
    stations: dict[str, StationMeta] = field(default_factory=dict)
    readings: dict[tuple[str, str], TimeSeries] = field(default_factory=dict)
    weather_cells: dict[str, Cell] = field(default_factory=dict)
    weather: dict[str, TimeSeries] = field(default_factory=dict)
    cams_cells: dict[str, Cell] = field(default_factory=dict)
    cams: dict[tuple[str, str], TimeSeries] = field(default_factory=dict)   # (cell, variable) -> GridValue
    fires: dict[str, s.Fire] = field(default_factory=dict)
    events: list[s.PollutionEvent] = field(default_factory=list)
    hotspots: list[s.Hotspot] = field(default_factory=list)
    hotspot_history: dict[str, tuple[datetime, int]] = field(default_factory=dict)
    status: dict[str, s.SourceStatus] = field(default_factory=dict)
    processed_until: datetime | None = None
    derived: dict[str, object] = field(default_factory=dict)  # engine caches (ward NAQI, grid, ...) keyed by name

    @property
    def is_replay(self) -> bool:
        return self.replay_episode is not None

    # -- pickling (serverless.py snapshots the processed live store to share it between instances)
    def __getstate__(self) -> dict:
        with self.lock:
            state = self.__dict__.copy()
        state.pop("lock", None)
        return state

    def __setstate__(self, state: dict) -> None:
        self.__dict__.update(state)
        self.lock = threading.RLock()

    # -- stations and readings
    def upsert_station(self, st: StationMeta) -> None:
        with self.lock:
            old = self.stations.get(st.id)
            if old is not None and (old.health, old.health_reasons) != ("ok", ()):
                st = replace(st, health=old.health, health_reasons=old.health_reasons)
            self.stations[st.id] = st

    def set_health(self, station_id: str, health: str, reasons: tuple[str, ...]) -> None:
        with self.lock:
            st = self.stations.get(station_id)
            if st:
                self.stations[station_id] = replace(st, health=health, health_reasons=reasons)

    def add_reading(self, r: s.Reading) -> None:
        t = clock.parse(r.provenance.observed_at)
        with self.lock:
            self.readings.setdefault((r.station_id, r.pollutant), TimeSeries()).put(t, r)

    def series(self, station_id: str, pollutant: str, hours: float, until: datetime | None = None) -> list[s.Reading]:
        until = until or clock.now()
        with self.lock:
            ts = self.readings.get((station_id, pollutant))
            return [] if ts is None else [v for _, v in ts.window(until - timedelta(hours=hours), until)]

    def latest(self, station_id: str, pollutant: str, until: datetime | None = None,
               max_age_h: float = 3) -> s.Reading | None:
        until = until or clock.now()
        with self.lock:
            ts = self.readings.get((station_id, pollutant))
            hit = ts.at_or_before(until, timedelta(hours=max_age_h)) if ts else None
            return hit[1] if hit else None

    def pollutants_of(self, station_id: str) -> list[str]:
        with self.lock:
            return sorted(p for (sid, p) in self.readings if sid == station_id)

    def last_reading_time(self, station_id: str, until: datetime | None = None) -> datetime | None:
        until = until or clock.now()
        with self.lock:
            times = [h[0] for (sid, _), ts in self.readings.items() if sid == station_id
                     for h in [ts.at_or_before(until)] if h]
            return max(times) if times else None

    # -- weather and CAMS grid
    def add_weather(self, cell: Cell, t: datetime, w: s.Weather) -> None:
        with self.lock:
            self.weather_cells[cell.id] = cell
            self.weather.setdefault(cell.id, TimeSeries()).put(t, w)

    def add_cams(self, cell: Cell, variable: str, t: datetime, gv: GridValue) -> None:
        with self.lock:
            self.cams_cells[cell.id] = cell
            self.cams.setdefault((cell.id, variable), TimeSeries()).put(t, gv)

    # -- fires and events
    def add_fire(self, f: s.Fire) -> None:
        with self.lock:
            self.fires[f.id] = f

    def add_event(self, e: s.PollutionEvent) -> None:
        with self.lock:
            self.events = [x for x in self.events if x.id != e.id] + [e]

    def set_status(self, st: s.SourceStatus) -> None:
        with self.lock:
            self.status[st.provider] = st

    def prune(self, now: datetime | None = None) -> None:
        cutoff = (now or clock.now()) - RETENTION
        with self.lock:
            for ts in list(self.readings.values()) + list(self.weather.values()) + list(self.cams.values()):
                ts.prune(cutoff)
            self.fires = {k: f for k, f in self.fires.items() if clock.parse(f.detected_at) > cutoff}
            self.events = [e for e in self.events if clock.parse(e.detected_at) > cutoff]


live = Store("live")
_replay: Store | None = None
_lock = threading.Lock()


def current() -> Store:
    with _lock:
        return _replay if _replay is not None else live


def set_replay(store: Store | None) -> None:
    global _replay
    with _lock:
        _replay = store


def replace_live(st: Store) -> None:
    """Serverless: serve a live store loaded from the shared snapshot (readers holding the old one keep it)."""
    global live
    live = st


def reset_live() -> Store:
    """Tests only."""
    global live
    live = Store("live")
    return live
