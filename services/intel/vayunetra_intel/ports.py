"""Ports: the only way Part B reaches Part A (master §4.1, signatures in §9.2).

Three adapters, chosen by PORTS_MODE:
- `stub`   — B's own fixtures in services/intel/fixtures/ports/ (default; works offline from minute one).
- `http`   — A's dev API on DATA_API_URL (default http://127.0.0.1:8000/api), mapped onto the §8.1 endpoints.
- `inproc` — imports `vayunetra_api.engines.ports_impl` (only after integration; never imported before merge).

Every adapter returns B's own contract models (schemas.py), so a contract drift on either side fails loudly here.
Module-level functions (`ports.naqi_now(...)` …) delegate to the adapter selected by `get_ports()`.
"""
from __future__ import annotations

import importlib
import json
import logging
import math
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any, Protocol

import httpx

from .config import FIXTURES_DIR, get_settings
from .schemas import Episode, FeatureCollection, Fire, Forecast, ForecastPoint, Hotspot, Naqi, Reading, Weather

log = logging.getLogger("vayunetra.intel.ports")

PORT_FUNCTIONS = ("naqi_now", "readings_near", "series", "weather_at", "wind_history", "fires_near", "features_near",
                  "forecast", "episode", "hotspots", "ward_series", "weather_normalised", "replay_clock")
PM_POLLUTANTS = ("pm25", "pm10", "no2", "so2", "co", "o3")


class PortError(RuntimeError):
    """A port could not answer (A unreachable, endpoint missing, or bad data)."""


class Ports(Protocol):
    mode: str

    def naqi_now(self, ward_id: str) -> Naqi: ...
    def readings_near(self, lat: float, lng: float, radius_km: float, hours: int) -> list[Reading]: ...
    def series(self, station_id: str, pollutant: str, hours: int) -> list[Reading]: ...
    def weather_at(self, lat: float, lng: float, at: datetime) -> Weather: ...
    def wind_history(self, lat: float, lng: float, hours: int) -> list[Weather]: ...
    def fires_near(self, lat: float, lng: float, radius_km: float, hours: int) -> list[Fire]: ...
    def features_near(self, lat: float, lng: float, radius_km: float, kinds: list[str]) -> FeatureCollection: ...
    def forecast(self, kind: str, id: str, pollutant: str) -> Forecast: ...
    def episode(self, ward_id: str) -> Episode | None: ...
    def hotspots(self) -> list[Hotspot]: ...
    def ward_series(self, ward_id: str, pollutant: str, hours: int) -> list[Reading]: ...
    def weather_normalised(self, ward_id: str, pollutant: str, hours: int) -> list[ForecastPoint]: ...
    def replay_clock(self) -> datetime: ...


# ---------- helpers
def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def parse_dt(s: str) -> datetime:
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _geom_point(geom: dict | None) -> tuple[float, float] | None:
    """Representative (lat, lng) of a GeoJSON geometry: the mean of its coordinates."""
    if not geom:
        return None
    pts: list[tuple[float, float]] = []

    def walk(c: Any) -> None:
        if isinstance(c, (list, tuple)) and len(c) >= 2 and all(isinstance(x, (int, float)) for x in c[:2]):
            pts.append((float(c[1]), float(c[0])))
        elif isinstance(c, (list, tuple)):
            for x in c:
                walk(x)

    walk(geom.get("coordinates"))
    if not pts:
        return None
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def _reading_time(r: Reading) -> datetime | None:
    t = r.provenance.observed_at or r.provenance.generated_at
    return parse_dt(t) if t else None


def _filter_features(fc: dict, lat: float, lng: float, radius_km: float, kinds: list[str] | None) -> FeatureCollection:
    out = []
    for f in fc.get("features", []):
        props = f.get("properties") or {}
        if kinds and props.get("kind") not in kinds:
            continue
        p = _geom_point(f.get("geometry"))
        if p is None or haversine_km(lat, lng, p[0], p[1]) <= radius_km:
            out.append(f)
    return FeatureCollection.model_validate({"type": "FeatureCollection", "features": out})


# ---------- stub adapter
class StubPorts:
    """Reads services/intel/fixtures/ports/*.json (a Diwali 2025 night spike in Kukatpally, origin='replay')."""
    mode = "stub"

    def __init__(self, fixtures_dir=None):
        self.dir = (fixtures_dir or FIXTURES_DIR) / "ports"

    @lru_cache(maxsize=None)
    def _raw(self, name: str) -> Any:
        return json.loads((self.dir / f"{name}.json").read_text(encoding="utf-8"))

    def naqi_now(self, ward_id: str) -> Naqi:
        data = self._raw("naqi_now")
        return Naqi.model_validate(data.get(ward_id) or data["_default"])

    def readings_near(self, lat, lng, radius_km, hours) -> list[Reading]:
        stations = self._raw("stations")
        near = {s["id"] for s in stations if haversine_km(lat, lng, s["lat"], s["lng"]) <= radius_km}
        rows = [Reading.model_validate(r) for r in self._raw("readings_near")]
        return self._last_hours([r for r in rows if r.station_id in near], hours)

    def series(self, station_id, pollutant, hours) -> list[Reading]:
        rows = [Reading.model_validate(r) for r in self._raw("series")]
        return self._last_hours([r for r in rows if r.station_id == station_id and r.pollutant == pollutant], hours)

    def weather_at(self, lat, lng, at) -> Weather:
        hist = self.wind_history(lat, lng, 48)
        if not hist:
            return Weather.model_validate(self._raw("weather_at"))
        target = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
        return min(hist, key=lambda w: abs((parse_dt(w.provenance.observed_at or w.provenance.generated_at) - target)
                                           .total_seconds()))

    def wind_history(self, lat, lng, hours) -> list[Weather]:
        rows = [Weather.model_validate(w) for w in self._raw("wind_history")]
        return rows[-hours:] if hours > 0 else []

    def fires_near(self, lat, lng, radius_km, hours) -> list[Fire]:
        clock = self.replay_clock()
        out = []
        for f in (Fire.model_validate(x) for x in self._raw("fires_near")):
            age_h = (clock - parse_dt(f.detected_at)).total_seconds() / 3600
            if haversine_km(lat, lng, f.lat, f.lng) <= radius_km and 0 <= age_h <= hours:
                out.append(f)
        return out

    def features_near(self, lat, lng, radius_km, kinds) -> FeatureCollection:
        return _filter_features(self._raw("features_near"), lat, lng, radius_km, kinds)

    def forecast(self, kind, id, pollutant) -> Forecast:
        f = Forecast.model_validate(self._raw("forecast"))
        return f.model_copy(update={"target": f.target.model_copy(update={"kind": kind, "id": id})})

    def episode(self, ward_id) -> Episode | None:
        data = self._raw("episode")
        return Episode.model_validate(data[ward_id]) if ward_id in data else None

    def hotspots(self) -> list[Hotspot]:
        return [Hotspot.model_validate(h) for h in self._raw("hotspots")]

    def ward_series(self, ward_id, pollutant, hours) -> list[Reading]:
        data = self._raw("ward_series")
        rows = [Reading.model_validate(r) for r in data.get(ward_id, data["_default"]) if r["pollutant"] == pollutant]
        return rows[-hours:] if hours > 0 else []      # hourly series; each ward's fixture has its own episode clock

    def weather_normalised(self, ward_id, pollutant, hours) -> list[ForecastPoint]:
        data = self._raw("weather_normalised")
        pts = [ForecastPoint.model_validate(p) for p in data.get(ward_id, data["_default"])]
        return pts[-hours:] if hours > 0 else []

    def replay_clock(self) -> datetime:
        return parse_dt(self._raw("replay_clock")["clock"])

    def ward_ids(self, lat: float | None = None, lng: float | None = None) -> list[str]:
        return sorted(k for k in self._raw("ward_series") if not k.startswith("_")) + ["kukatpally"]

    def _last_hours(self, rows: list[Reading], hours: int) -> list[Reading]:
        clock = self.replay_clock()
        out = []
        for r in rows:
            t = _reading_time(r)
            if t is None or 0 <= (clock - t).total_seconds() / 3600 <= hours:
                out.append(r)
        return out


# ---------- http adapter
class Http81Ports:
    """Fallback: maps each port onto A's §8.1 endpoints, composing several calls where §8.1 has no direct one."""
    mode = "http"

    def __init__(self, base_url: str | None = None, client: httpx.Client | None = None, timeout: float | None = None):
        s = get_settings()
        self.base = (base_url or s.data_api_url).rstrip("/")
        self.client = client or httpx.Client(timeout=timeout or s.data_api_timeout_s)

    def _get(self, path: str, **params) -> Any:
        url = f"{self.base}{path}"
        try:
            r = self.client.get(url, params={k: v for k, v in params.items() if v is not None})
        except httpx.HTTPError as e:
            raise PortError(f"A unreachable at {url}: {type(e).__name__}") from e
        if r.status_code >= 400:
            raise PortError(f"A returned {r.status_code} for {path}")
        return r.json()

    def naqi_now(self, ward_id) -> Naqi:
        return Naqi.model_validate(self._get("/air/now", ward_id=ward_id)["naqi"])

    def _stations(self) -> list[dict]:
        return self._get("/air/stations")

    def readings_near(self, lat, lng, radius_km, hours) -> list[Reading]:
        # §8.1 has no "near" endpoint: stations within radius → /air/series per pollutant.
        out: list[Reading] = []
        for st in self._stations():
            if haversine_km(lat, lng, st["lat"], st["lng"]) > radius_km:
                continue
            for p in PM_POLLUTANTS:
                try:
                    out += self.series(st["id"], p, hours)
                except PortError:
                    continue
        return out

    def series(self, station_id, pollutant, hours) -> list[Reading]:
        rows = self._get("/air/series", station_id=station_id, pollutant=pollutant, hours=hours)
        return [Reading.model_validate(r) for r in rows]

    def weather_at(self, lat, lng, at) -> Weather:
        # §8.1 serves current weather only; A's virtual clock makes "now" the replay time.
        return Weather.model_validate(self._get("/weather/now", lat=lat, lng=lng))

    def wind_history(self, lat, lng, hours) -> list[Weather]:
        # Not in §8.1: uses A's additive /weather/history when present, else the current weather only.
        try:
            rows = self._get("/weather/history", lat=lat, lng=lng, hours=hours)
            return [Weather.model_validate(w) for w in rows]
        except PortError:
            log.info("A has no /weather/history yet; wind_history falls back to current weather")
            return [self.weather_at(lat, lng, self.replay_clock())]

    def fires_near(self, lat, lng, radius_km, hours) -> list[Fire]:
        rows = [Fire.model_validate(f) for f in self._get("/fires", since_h=hours)]
        return [f for f in rows if haversine_km(lat, lng, f.lat, f.lng) <= radius_km]

    def features_near(self, lat, lng, radius_km, kinds) -> FeatureCollection:
        feats: list[dict] = []
        for k in kinds:
            fc = self._get("/meta/features", kind=k)
            for f in fc.get("features", []):
                f.setdefault("properties", {}).setdefault("kind", k)
                feats.append(f)
        return _filter_features({"features": feats}, lat, lng, radius_km, None)

    def forecast(self, kind, id, pollutant) -> Forecast:
        return Forecast.model_validate(self._get("/forecast", kind=kind, id=id, pollutant=pollutant))

    def episode(self, ward_id) -> Episode | None:
        for e in self._get("/episodes"):
            if e.get("ward_id") == ward_id:
                return Episode.model_validate(e)
        return None

    def hotspots(self) -> list[Hotspot]:
        return [Hotspot.model_validate(h) for h in self._get("/hotspots")]

    def ward_series(self, ward_id, pollutant, hours) -> list[Reading]:
        # Not in §8.1: every station in the ward → /air/series (caller aggregates by hour).
        out: list[Reading] = []
        for st in self._stations():
            if st.get("ward_id") == ward_id:
                try:
                    out += self.series(st["id"], pollutant, hours)
                except PortError:
                    continue
        return out

    def weather_normalised(self, ward_id, pollutant, hours) -> list[ForecastPoint]:
        # Not in §8.1: A's additive /trend/weather-normalised (A16).
        rows = self._get("/trend/weather-normalised", ward_id=ward_id, pollutant=pollutant, hours=hours)
        return [ForecastPoint.model_validate(p) for p in rows]

    def ward_ids(self, lat: float | None = None, lng: float | None = None, limit: int = 20,
                 exclude_km: float = 3.0) -> list[str]:
        """Candidate comparison wards from A's /meta/wards: the `limit` nearest, skipping neighbours within
        `exclude_km` (they may share the treatment's effect)."""
        fc = self._get("/meta/wards")
        wards = []
        for f in fc.get("features", []):
            p = f.get("properties") or {}
            c = p.get("centroid")
            if p.get("id") and c:
                d = haversine_km(lat, lng, c[1], c[0]) if lat is not None else 0.0
                if lat is None or d >= exclude_km:
                    wards.append((d, p["id"]))
        return [w for _, w in sorted(wards)[:limit]]

    def replay_clock(self) -> datetime:
        st = self._get("/replay/state")
        return parse_dt(st["clock"]) if st.get("active") and st.get("clock") else datetime.now(timezone.utc)


_RESULT_MODELS: dict[str, tuple[Any, bool]] = {
    "naqi_now": (Naqi, False), "readings_near": (Reading, True), "series": (Reading, True),
    "weather_at": (Weather, False), "wind_history": (Weather, True), "fires_near": (Fire, True),
    "features_near": (FeatureCollection, False), "forecast": (Forecast, False), "episode": (Episode, False),
    "hotspots": (Hotspot, True), "ward_series": (Reading, True), "weather_normalised": (ForecastPoint, True),
}
_MISSING = object()


class HttpPorts(Http81Ports):
    """A's dev API. Prefers A's additive `POST /api/ports/{name}` (runs exactly A's ports_impl function);
    falls back to the §8.1 composition for functions A does not list as live."""

    def __init__(self, base_url: str | None = None, client: httpx.Client | None = None, timeout: float | None = None):
        super().__init__(base_url, client, timeout)
        self._live: set[str] | None = None

    def live_ports(self) -> set[str]:
        if self._live is None:
            try:
                r = self.client.get(f"{self.base}/ports")
                self._live = {p["name"] for p in r.json() if p.get("live")} if r.status_code == 200 else set()
            except (httpx.HTTPError, ValueError, TypeError, KeyError):
                self._live = set()
        return self._live

    def _port(self, name: str, **kwargs) -> Any:
        if name not in self.live_ports():
            return _MISSING
        url = f"{self.base}/ports/{name}"
        body = {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in kwargs.items()}
        try:
            r = self.client.post(url, json=body)
        except httpx.HTTPError as e:
            raise PortError(f"A unreachable at {url}: {type(e).__name__}") from e
        if r.status_code >= 400:
            raise PortError(f"A returned {r.status_code} for ports/{name}")
        data = r.json() if r.content.strip() else None
        if name == "replay_clock":
            return parse_dt(data["now"])
        model, many = _RESULT_MODELS[name]
        if data is None:
            return None
        return [model.model_validate(x) for x in data] if many else model.model_validate(data)

    def _via(self, name: str, fallback, **kwargs):
        out = self._port(name, **kwargs)
        return fallback(**kwargs) if out is _MISSING else out

    def naqi_now(self, ward_id):
        return self._via("naqi_now", super().naqi_now, ward_id=ward_id)

    def readings_near(self, lat, lng, radius_km, hours):
        return self._via("readings_near", super().readings_near, lat=lat, lng=lng, radius_km=radius_km, hours=hours)

    def series(self, station_id, pollutant, hours):
        return self._via("series", super().series, station_id=station_id, pollutant=pollutant, hours=hours)

    def weather_at(self, lat, lng, at):
        return self._via("weather_at", super().weather_at, lat=lat, lng=lng, at=at)

    def wind_history(self, lat, lng, hours):
        return self._via("wind_history", super().wind_history, lat=lat, lng=lng, hours=hours)

    def fires_near(self, lat, lng, radius_km, hours):
        return self._via("fires_near", super().fires_near, lat=lat, lng=lng, radius_km=radius_km, hours=hours)

    def features_near(self, lat, lng, radius_km, kinds):
        return self._via("features_near", super().features_near, lat=lat, lng=lng, radius_km=radius_km, kinds=kinds)

    def forecast(self, kind, id, pollutant):
        return self._via("forecast", super().forecast, kind=kind, id=id, pollutant=pollutant)

    def episode(self, ward_id):
        return self._via("episode", super().episode, ward_id=ward_id)

    def hotspots(self):
        return self._via("hotspots", super().hotspots)

    def ward_series(self, ward_id, pollutant, hours):
        return self._via("ward_series", super().ward_series, ward_id=ward_id, pollutant=pollutant, hours=hours)

    def weather_normalised(self, ward_id, pollutant, hours):
        return self._via("weather_normalised", super().weather_normalised, ward_id=ward_id, pollutant=pollutant,
                         hours=hours)

    def replay_clock(self):
        return self._via("replay_clock", super().replay_clock)


# ---------- inproc adapter (integration only)
def _to_model(model, value):
    if value is None:
        return None
    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="json")
    return model.model_validate(value)


class InprocPorts:
    """Calls A's engine functions directly. Only valid after integration, when vayunetra_api is importable."""
    mode = "inproc"

    def __init__(self, module: Any = None):
        if module is None:
            try:
                module = importlib.import_module("vayunetra_api.engines.ports_impl")
            except ImportError as e:
                raise PortError("PORTS_MODE=inproc needs vayunetra_api (available after integration)") from e
        self.impl = module

    def _call(self, name: str, *args):
        try:
            return getattr(self.impl, name)(*args)
        except NotImplementedError as e:
            raise PortError(f"A has not implemented ports_impl.{name} yet") from e

    def naqi_now(self, ward_id):
        return _to_model(Naqi, self._call("naqi_now", ward_id))

    def readings_near(self, lat, lng, radius_km, hours):
        return [_to_model(Reading, r) for r in self._call("readings_near", lat, lng, radius_km, hours)]

    def series(self, station_id, pollutant, hours):
        return [_to_model(Reading, r) for r in self._call("series", station_id, pollutant, hours)]

    def weather_at(self, lat, lng, at):
        return _to_model(Weather, self._call("weather_at", lat, lng, at))

    def wind_history(self, lat, lng, hours):
        return [_to_model(Weather, w) for w in self._call("wind_history", lat, lng, hours)]

    def fires_near(self, lat, lng, radius_km, hours):
        return [_to_model(Fire, f) for f in self._call("fires_near", lat, lng, radius_km, hours)]

    def features_near(self, lat, lng, radius_km, kinds):
        return _to_model(FeatureCollection, self._call("features_near", lat, lng, radius_km, kinds))

    def forecast(self, kind, id, pollutant):
        return _to_model(Forecast, self._call("forecast", kind, id, pollutant))

    def episode(self, ward_id):
        return _to_model(Episode, self._call("episode", ward_id))

    def hotspots(self):
        return [_to_model(Hotspot, h) for h in self._call("hotspots")]

    def ward_series(self, ward_id, pollutant, hours):
        return [_to_model(Reading, r) for r in self._call("ward_series", ward_id, pollutant, hours)]

    def weather_normalised(self, ward_id, pollutant, hours):
        return [_to_model(ForecastPoint, p) for p in self._call("weather_normalised", ward_id, pollutant, hours)]

    def ward_ids(self, lat=None, lng=None):
        fn = getattr(self.impl, "ward_ids", None)
        return list(fn()) if fn else []

    def replay_clock(self):
        dt = self._call("replay_clock")
        return dt if isinstance(dt, datetime) else parse_dt(str(dt))


# ---------- selection
_ADAPTERS = {"stub": StubPorts, "http": HttpPorts, "inproc": InprocPorts}
_current: Ports | None = None
_override: Ports | None = None


def get_ports() -> Ports:
    global _current
    if _override is not None:
        return _override
    mode = get_settings().ports_mode
    if _current is None or _current.mode != mode:
        _current = _ADAPTERS[mode]()
    return _current


def set_ports(adapter: Ports | None) -> None:
    """Override the adapter (tests, integration wiring). None goes back to PORTS_MODE."""
    global _override
    _override = adapter


def naqi_now(ward_id: str) -> Naqi:
    return get_ports().naqi_now(ward_id)


def readings_near(lat: float, lng: float, radius_km: float, hours: int) -> list[Reading]:
    return get_ports().readings_near(lat, lng, radius_km, hours)


def series(station_id: str, pollutant: str, hours: int) -> list[Reading]:
    return get_ports().series(station_id, pollutant, hours)


def weather_at(lat: float, lng: float, at: datetime) -> Weather:
    return get_ports().weather_at(lat, lng, at)


def wind_history(lat: float, lng: float, hours: int) -> list[Weather]:
    return get_ports().wind_history(lat, lng, hours)


def fires_near(lat: float, lng: float, radius_km: float, hours: int) -> list[Fire]:
    return get_ports().fires_near(lat, lng, radius_km, hours)


def features_near(lat: float, lng: float, radius_km: float, kinds: list[str]) -> FeatureCollection:
    return get_ports().features_near(lat, lng, radius_km, kinds)


def forecast(kind: str, id: str, pollutant: str) -> Forecast:
    return get_ports().forecast(kind, id, pollutant)


def episode(ward_id: str) -> Episode | None:
    return get_ports().episode(ward_id)


def hotspots() -> list[Hotspot]:
    return get_ports().hotspots()


def ward_series(ward_id: str, pollutant: str, hours: int) -> list[Reading]:
    return get_ports().ward_series(ward_id, pollutant, hours)


def weather_normalised(ward_id: str, pollutant: str, hours: int) -> list[ForecastPoint]:
    return get_ports().weather_normalised(ward_id, pollutant, hours)


def replay_clock() -> datetime:
    return get_ports().replay_clock()


def ward_ids(lat: float | None = None, lng: float | None = None) -> list[str]:
    """B-internal helper (not a §9.2 port): candidate wards for verification's comparison-ward matching."""
    try:
        return get_ports().ward_ids(lat, lng)
    except Exception:          # noqa: BLE001
        return []
