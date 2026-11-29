"""Pydantic models for every master-spec §7 type Part A returns. Field names, types and optionality match §7.3 exactly.

- `extra="forbid"`: a fixture or engine output with an unknown field fails validation, so drift is caught in tests.
- TypeScript `field?: T` -> Python `field: T | None = None`; responses are dumped with exclude_none, so absent
  optional fields are omitted rather than sent as null.
- Coordinates: `centroid: [number, number]` is **[lng, lat]** (GeoJSON order), see docs/contract-notes/A.md.
- Contract changes are additive only and logged in docs/contract-notes/A.md.
"""
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

# ---------------------------------------------------------------- enums (§7.1, §7.3)

Origin = Literal["observed", "modelled", "forecast", "interpolated", "simulated", "replay"]
Pollutant = Literal["pm25", "pm10", "no2", "so2", "co", "o3", "nh3"]
NaqiBand = Literal["good", "satisfactory", "moderate", "poor", "very_poor", "severe"]
Severity = Literal["warning", "severe", "critical"]
FeatureKind = Literal["roads_major", "industrial", "construction", "school", "hospital"]

POLLUTANTS: tuple[str, ...] = ("pm25", "pm10", "no2", "so2", "co", "o3", "nh3")
FEATURE_KINDS: tuple[str, ...] = ("roads_major", "industrial", "construction", "school", "hospital")


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- §7.1 provenance

class Uncertainty(Contract):
    kind: Literal["interval", "range", "strength", "quality"]
    low: float | None = None
    high: float | None = None
    level: Literal["low", "medium", "high"] | None = None
    note: str | None = None


class Provenance(Contract):
    origin: Origin
    provider: str
    is_simulated: bool
    observed_at: str | None = None
    generated_at: str
    resolution: str
    averaging_period: str | None = None
    quality_score: float | None = Field(default=None, ge=0, le=1)
    uncertainty: Uncertainty | None = None
    lineage: list[str] | None = None
    stale: bool | None = None


# ---------------------------------------------------------------- §7.3 types A returns

class Ward(Contract):
    id: str
    name: str
    centroid: tuple[float, float]  # [lng, lat]
    population: float | None = None


class Naqi(Contract):
    value: float
    band: NaqiBand
    dominant: Pollutant
    sufficient: bool
    sub_indices: dict[Pollutant, float]
    provenance: Provenance


class Station(Contract):
    id: str
    name: str
    lat: float
    lng: float
    ward_id: str
    kind: Literal["reference", "lowcost", "grid", "simulated"]
    provider: str
    is_simulated: bool
    health: Literal["ok", "stale", "flatline", "drift", "offline"]
    naqi: Naqi | None = None


class Reading(Contract):
    station_id: str
    pollutant: Pollutant
    value: float
    unit: Literal["ug/m3", "mg/m3", "ppb"]
    provenance: Provenance


class Weather(Contract):
    temp_c: float
    rh: float
    wind_speed_ms: float
    wind_dir_deg: float
    pressure_hpa: float | None = None
    blh_m: float | None = None
    precip_mm: float | None = None
    provenance: Provenance


class Place(Contract):
    ward_id: str
    name: str
    lat: float
    lng: float


class AirNow(Contract):
    place: Place
    naqi: Naqi
    readings: list[Reading]
    weather: Weather
    cigarettes_equiv: float | None = None


class Fire(Contract):
    id: str
    lat: float
    lng: float
    detected_at: str
    frp: float | None = None
    confidence: str
    provenance: Provenance


class GeoPolygon(Contract):
    type: Literal["Polygon"]
    coordinates: list[list[tuple[float, float]]]  # rings of [lng, lat]


class HotspotFactor(Contract):
    name: str
    value: float
    weight: float


class SensitiveSite(Contract):
    kind: Literal["school", "hospital"]
    name: str


class Hotspot(Contract):
    id: str
    centroid: tuple[float, float]  # [lng, lat]
    polygon: GeoPolygon
    ward_ids: list[str]
    peak_pm25: float
    duration_h: float
    severity: Severity
    exposure_priority: float
    factors: list[HotspotFactor]
    sensitive_sites: list[SensitiveSite]
    provenance: Provenance


class ForecastPoint(Contract):
    valid_at: str
    horizon_h: float
    p10: float
    p50: float
    p90: float
    cams: float | None = None
    persistence: float | None = None
    observed: float | None = None


class ForecastTarget(Contract):
    kind: Literal["station", "ward"]
    id: str


class Driver(Contract):
    feature: str
    impact: float


class Forecast(Contract):
    target: ForecastTarget
    pollutant: Pollutant | Literal["naqi"]
    issued_at: str
    model_version: str
    points: list[ForecastPoint]
    drivers: list[Driver] | None = None
    provenance: Provenance


class Episode(Contract):
    ward_id: str
    threshold: float
    probability: float = Field(ge=0, le=1)
    start_at: str | None = None
    peak_at: str | None = None
    peak_value: float | None = None
    duration_h: float | None = None
    graded_stage: Literal["I", "II", "III", "IV"] | None = None
    provenance: Provenance


class PollutionEvent(Contract):
    id: str
    ward_id: str
    lat: float
    lng: float
    pollutant: Pollutant
    value: float
    baseline: float
    z: float
    detected_at: str
    station_ids: list[str]
    severity: Severity
    is_replay: bool


class MetricBaseline(Contract):
    name: str
    value: float


class ModelMetric(Contract):
    model: str
    version: str
    metric: str
    horizon_h: float | None = None
    value: float
    baseline: MetricBaseline | None = None
    split: str
    computed_at: str


class SourceStatus(Contract):
    provider: str
    last_success: str | None = None
    freshness_min: float | None = None
    is_simulated: bool
    licence: str
    ok: bool


class ReplayState(Contract):
    active: bool
    episode_id: str | None = None
    clock: str | None = None
    step_h: float | None = None


class ApiErrorBody(Contract):
    code: str
    message: str
    detail: Any = None


class ApiError(Contract):
    error: ApiErrorBody


# ---------------------------------------------------------------- §8.1 endpoint shapes

class Health(Contract):
    ok: bool
    mode: str
    replay: ReplayState
    versions: dict[str, str]


class WardNaqi(Contract):
    ward_id: str
    naqi: Naqi


class ReplayStartBody(Contract):
    episode_id: str


class ReplayStepBody(Contract):
    hours: float = Field(gt=0, le=168)


# GeoJSON. Geometry is validated loosely (type + coordinates); properties are typed per endpoint.

class Geometry(Contract):
    type: Literal["Point", "LineString", "Polygon", "MultiPoint", "MultiLineString", "MultiPolygon"]
    coordinates: list[Any]


class WardFeature(Contract):
    type: Literal["Feature"]
    geometry: Geometry
    properties: Ward


class WardCollection(Contract):
    type: Literal["FeatureCollection"]
    features: list[WardFeature]


class MapFeatureProps(Contract):
    id: str
    kind: FeatureKind
    name: str | None = None
    source: str  # 'osm' once A1 fetches from Overpass


class MapFeature(Contract):
    type: Literal["Feature"]
    geometry: Geometry
    properties: MapFeatureProps


class MapFeatureCollection(Contract):
    type: Literal["FeatureCollection"]
    features: list[MapFeature]


class GridProps(Contract):
    value: float
    provenance: Provenance


class GridPoint(Contract):
    type: Literal["Point"]
    coordinates: tuple[float, float]  # [lng, lat]


class GridFeature(Contract):
    type: Literal["Feature"]
    geometry: GridPoint
    properties: GridProps


class GridCollection(Contract):
    type: Literal["FeatureCollection"]
    features: list[GridFeature]


# leaflet-velocity input: [U record, V record], GRIB2-style headers (parameterCategory 2, parameterNumber 2 = U, 3 = V)

class VelocityHeader(Contract):
    parameterCategory: int
    parameterNumber: Literal[2, 3]
    parameterNumberName: str
    parameterUnit: str
    nx: int
    ny: int
    lo1: float
    la1: float
    lo2: float
    la2: float
    dx: float
    dy: float
    refTime: str


class VelocityRecord(Contract):
    header: VelocityHeader
    data: list[float]
