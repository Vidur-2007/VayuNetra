"""Data backends behind the §8.1 routers.

FixtureBackend  DATA_MODE=fixtures: everything from data/fixtures (P0 behaviour, kept for offline frontend work).
LiveBackend     DATA_MODE=live: geo layer, ingestion store, engines and replay. Methods not yet live fall back to the
                fixture implementation; docs/progress/A.md says which.
Routers call `backend()`; tests may swap it with `set_backend()`.
"""
from __future__ import annotations

from datetime import timedelta

from . import fixtures as fx
from . import geodata, store
from . import schemas as s
from .core import clock
from .engines import airquality, forecast_interim, hotspots, windfield
from .core.config import get_settings
from .core.errors import ApiException, not_found
from .geo import haversine_km

MAX_WARD_DISTANCE_KM = 25.0  # beyond this from every ward centroid a place is outside coverage


def outside_coverage(lat: float, lng: float) -> ApiException:
    return ApiException(404, "outside_coverage", "This place is outside the area VayuNetra covers (Hyderabad).",
                        {"lat": lat, "lng": lng})


class FixtureBackend:
    mode = "fixtures"

    # -- meta
    def wards(self) -> s.WardCollection:
        return fx.load("wards.json")

    def features(self, kind: str) -> s.MapFeatureCollection:
        fc: s.MapFeatureCollection = fx.load("features.json")
        return s.MapFeatureCollection(type="FeatureCollection", features=[f for f in fc.features if f.properties.kind == kind])

    # -- air
    def _nearest_fixture_ward(self, lat: float, lng: float) -> str:
        wards: s.WardCollection = fx.load("wards.json")
        best = min(wards.features, key=lambda f: haversine_km(lat, lng, f.properties.centroid[1], f.properties.centroid[0]))
        c = best.properties.centroid
        if haversine_km(lat, lng, c[1], c[0]) > MAX_WARD_DISTANCE_KM:
            raise outside_coverage(lat, lng)
        return best.properties.id

    def air_now(self, ward_id: str | None, lat: float | None, lng: float | None) -> s.AirNow:
        by_ward = {a.place.ward_id: a for a in fx.load("air_now.json")}
        if ward_id is None:
            ward_id = self._nearest_fixture_ward(lat, lng)
        if ward_id not in by_ward:
            raise not_found(f"ward {ward_id!r}")
        return by_ward[ward_id]

    def stations(self) -> list[s.Station]:
        return fx.load("stations.json")

    def series(self, station_id: str, pollutant: str, hours: int) -> list[s.Reading]:
        if station_id not in {st.id for st in fx.load("stations.json")}:
            raise not_found(f"station {station_id!r}")
        readings: list[s.Reading] = fx.load("series.json").get(station_id, {}).get(pollutant, [])
        since = fx.fixture_clock() - timedelta(hours=hours)
        return [r for r in readings if clock.parse(r.provenance.observed_at) > since]

    def grid(self, pollutant: str) -> s.GridCollection:
        return fx.load("grid.json").get(pollutant) or s.GridCollection(type="FeatureCollection", features=[])

    def air_wards(self) -> list[s.WardNaqi]:
        return fx.load("air_wards.json")

    def weather_now(self, lat: float, lng: float) -> s.Weather:
        self._nearest_fixture_ward(lat, lng)
        return fx.load("weather_now.json")

    def wind_field(self) -> list[s.VelocityRecord]:
        return fx.load("wind_field.json")

    def fires(self, since_h: int) -> list[s.Fire]:
        since = fx.fixture_clock() - timedelta(hours=since_h)
        return [f for f in fx.load("fires.json") if clock.parse(f.detected_at) > since]

    # -- analysis
    def hotspots(self) -> list[s.Hotspot]:
        return fx.load("hotspots.json")

    def _known_target(self, kind: str, id: str) -> bool:  # noqa: A002
        if kind == "ward":
            return id in {f.properties.id for f in self.wards().features}
        return id in {st.id for st in self.stations()}

    def forecast(self, kind: str, id: str, pollutant: str, explain: bool) -> s.Forecast:  # noqa: A002
        if not self._known_target(kind, id):
            raise not_found(f"{kind} {id!r}")
        templates = fx.load("forecasts.json")
        template = next((f for f in templates if f.pollutant == pollutant), None)
        if template is None:
            raise not_found(f"forecast for {pollutant}", {"available": [f.pollutant for f in templates]})
        return template.model_copy(update={"target": s.ForecastTarget(kind=kind, id=id),
                                           "drivers": template.drivers if explain else None})

    def episodes(self) -> list[s.Episode]:
        return fx.load("episodes.json")

    def events_recent(self, hours: int) -> list[s.PollutionEvent]:
        since = fx.fixture_clock() - timedelta(hours=hours)
        return [e for e in fx.load("events.json") if clock.parse(e.detected_at) > since]

    def metrics(self) -> list[s.ModelMetric]:
        return fx.load("metrics.json")

    def sources(self) -> list[s.SourceStatus]:
        return fx.load("sources.json")


class LiveBackend(FixtureBackend):
    mode = "live"

    # -- A1 geo layer
    def wards(self) -> s.WardCollection:
        return geodata.ward_collection()

    def features(self, kind: str) -> s.MapFeatureCollection:
        return geodata.features(kind)

    # -- A2 ingestion
    def _coverage(self, lat: float, lng: float) -> None:
        if geodata.nearest_ward(lat, lng)[1] > MAX_WARD_DISTANCE_KM:
            raise outside_coverage(lat, lng)

    # -- A4 NAQI
    def stations(self) -> list[s.Station]:
        st = store.current()
        cur = airquality.current(st, clock.now())
        with st.lock:
            metas = sorted(st.stations.values(), key=lambda m: m.id)
        return [s.Station(id=m.id, name=m.name, lat=m.lat, lng=m.lng, ward_id=m.ward_id, kind=m.kind, provider=m.provider,
                          is_simulated=m.is_simulated, health=m.health, naqi=cur["station"].get(m.id)) for m in metas]

    def air_wards(self) -> list[s.WardNaqi]:
        cur = airquality.current(store.current(), clock.now())
        return [s.WardNaqi(ward_id=wid, naqi=n) for wid, n in sorted(cur["ward"].items())]

    def _resolve_ward(self, ward_id: str | None, lat: float | None, lng: float | None) -> tuple[str, float, float]:
        if ward_id is not None:
            w = geodata.ward(ward_id)
            if w is None:
                raise not_found(f"ward {ward_id!r}")
            return ward_id, w.lat, w.lng
        wid = geodata.ward_for_point(lat, lng)
        if wid is None:
            wid, km = geodata.nearest_ward(lat, lng)
            if km > MAX_WARD_DISTANCE_KM:
                raise outside_coverage(lat, lng)
        return wid, lat, lng

    def air_now(self, ward_id: str | None, lat: float | None, lng: float | None) -> s.AirNow:
        wid, plat, plng = self._resolve_ward(ward_id, lat, lng)
        st = store.current()
        now = clock.now()
        cur = airquality.current(st, now)
        n = cur["ward"].get(wid)
        weather = weather_at(st, plat, plng, now)
        if n is None or weather is None:
            raise ApiException(503, "no_data", "No air-quality data for this ward yet (ingestion has not completed).")
        readings = self._latest_readings(st, plat, plng, now)
        mix = cur["mix"].get(wid)
        pm25 = mix.conc.get("pm25") if mix else None
        return s.AirNow(place=s.Place(ward_id=wid, name=geodata.ward(wid).name, lat=plat, lng=plng), naqi=n,
                        readings=readings, weather=weather,
                        cigarettes_equiv=round(pm25 / 22, 1) if pm25 is not None else None)

    def _latest_readings(self, st: store.Store, lat: float, lng: float, now) -> list[s.Reading]:
        """Latest hourly reading per pollutant: nearest healthy reference station within 10 km, else nearest CAMS cell."""
        with st.lock:
            metas = list(st.stations.values())
        ranked = sorted(((haversine_km(lat, lng, m.lat, m.lng), m) for m in metas), key=lambda x: x[0])
        out = []
        for pol in s.POLLUTANTS:
            pick = None
            for d, m in ranked:
                ok_ref = m.kind == "reference" and m.health not in airquality.UNHEALTHY and d <= airquality.REF_RADIUS_KM
                if ok_ref or m.kind == "grid":
                    r = st.latest(m.id, pol, now)
                    if r is not None and (ok_ref or pick is None):
                        pick = r
                        if ok_ref:
                            break
            if pick is not None:
                out.append(pick)
        return out

    def series(self, station_id: str, pollutant: str, hours: int) -> list[s.Reading]:
        st = store.current()
        if station_id not in st.stations:
            raise not_found(f"station {station_id!r}")
        return st.series(station_id, pollutant, hours)

    def weather_now(self, lat: float, lng: float) -> s.Weather:
        self._coverage(lat, lng)
        w = weather_at(store.current(), lat, lng, clock.now())
        if w is None:
            raise ApiException(503, "no_data", "No weather data yet (ingestion has not completed).")
        return w

    def fires(self, since_h: int) -> list[s.Fire]:
        since = clock.now() - timedelta(hours=since_h)
        st = store.current()
        with st.lock:
            fires = list(st.fires.values())
        return sorted((f for f in fires if since < clock.parse(f.detected_at) <= clock.now()), key=lambda f: f.detected_at)

    # -- A10 interim forecast / episodes (CAMS-based until A12-A15), A17 wind field, A13 metrics
    def wind_field(self) -> list[s.VelocityRecord]:
        wf = windfield.wind_field(store.current())
        if wf is None:
            raise ApiException(503, "no_data", "No wind data yet (ingestion has not completed).")
        return wf

    def forecast(self, kind: str, id: str, pollutant: str, explain: bool) -> s.Forecast:  # noqa: A002
        st = store.current()
        known = geodata.ward(id) is not None if kind == "ward" else id in st.stations
        if not known:
            raise not_found(f"{kind} {id!r}")
        if pollutant not in ("pm25", "pm10", "naqi"):
            raise not_found(f"forecast for {pollutant}", {"available": ["pm25", "pm10", "naqi"]})
        fc = forecast_interim.forecast(st, kind, id, pollutant)
        if fc is None:
            raise ApiException(503, "no_data", "No CAMS forecast available yet (ingestion has not completed).")
        return fc  # drivers (explain=true) arrive with A20

    def episodes(self) -> list[s.Episode]:
        return forecast_interim.episodes(store.current())

    def metrics(self) -> list[s.ModelMetric]:
        return []  # no model evaluated yet: A13 (forecast vs persistence/CAMS) and A18 (anomaly/episode) fill this

    # -- A9 grid and hotspots
    def grid(self, pollutant: str) -> s.GridCollection:
        return hotspots.grid_geojson(store.current(), pollutant, clock.now())

    def hotspots(self) -> list[s.Hotspot]:
        st = store.current()
        with st.lock:
            return list(st.hotspots)

    def events_recent(self, hours: int) -> list[s.PollutionEvent]:
        now = clock.now()
        since = now - timedelta(hours=hours)
        st = store.current()
        with st.lock:
            evs = list(st.events)
        return sorted((e for e in evs if since < clock.parse(e.detected_at) <= now), key=lambda e: e.detected_at)

    def sources(self) -> list[s.SourceStatus]:
        now = clock.now()
        st = store.current()
        with st.lock:
            rows = sorted(st.status.values(), key=lambda x: x.provider)
        return [r.model_copy(update={"freshness_min": round((now - clock.parse(r.last_success)).total_seconds() / 60, 1)})
                if r.last_success else r for r in rows]


def nearest_cell(cells, lat: float, lng: float):
    return min(cells, key=lambda c: haversine_km(lat, lng, c.lat, c.lng)) if cells else None


def weather_at(st: store.Store, lat: float, lng: float, at, max_age_h: float = 48) -> s.Weather | None:
    with st.lock:
        cell = nearest_cell(list(st.weather_cells.values()), lat, lng)
        if cell is None:
            return None
        hit = st.weather[cell.id].at_or_before(at, timedelta(hours=max_age_h))
    return hit[1] if hit else None


_backend: FixtureBackend | None = None


def backend() -> FixtureBackend:
    global _backend
    if _backend is None:
        _backend = LiveBackend() if get_settings().data_mode == "live" else FixtureBackend()
    return _backend


def set_backend(b: FixtureBackend | None) -> None:
    global _backend
    _backend = b
