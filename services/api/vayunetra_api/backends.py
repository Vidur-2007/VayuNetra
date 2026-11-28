"""Data backends behind the §8.1 routers.

FixtureBackend  DATA_MODE=fixtures: everything from data/fixtures (P0 behaviour, kept for offline frontend work).
LiveBackend     DATA_MODE=live: geo layer, ingestion store, engines and replay. Methods not yet live fall back to the
                fixture implementation; docs/progress/A.md says which.
Routers call `backend()`; tests may swap it with `set_backend()`.
"""
from __future__ import annotations

from datetime import timedelta

from . import fixtures as fx
from . import geodata
from . import schemas as s
from .core import clock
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


_backend: FixtureBackend | None = None


def backend() -> FixtureBackend:
    global _backend
    if _backend is None:
        _backend = LiveBackend() if get_settings().data_mode == "live" else FixtureBackend()
    return _backend


def set_backend(b: FixtureBackend | None) -> None:
    global _backend
    _backend = b
