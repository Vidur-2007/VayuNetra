"""Master spec §7 contract as Pydantic models — field names, types and optionality copied exactly.

TS `field?: T` → `field: T | None = None`, and is omitted from JSON when unset (see `dump`).
Every model forbids unknown fields so fixtures and responses cannot drift from the contract.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

# ---------- enums (§7.3)
Origin = Literal["observed", "modelled", "forecast", "interpolated", "simulated", "replay"]
Pollutant = Literal["pm25", "pm10", "no2", "so2", "co", "o3", "nh3"]
NaqiBand = Literal["good", "satisfactory", "moderate", "poor", "very_poor", "severe"]
SourceCategory = Literal[
    "traffic", "construction_dust", "industry", "waste_burning", "biomass_burning", "road_dust",
    "natural_dust", "regional_transport", "household", "other",
]
IncidentStatus = Literal[
    "detected", "investigating", "awaiting_approval", "action_assigned", "verifying", "closed", "dismissed",
]
Lang = Literal["en", "hi", "te"]
Severity = Literal["warning", "severe", "critical"]
AgentStepKind = Literal[
    "step_started", "tool_called", "tool_result", "finding", "hypothesis_ranked", "verifier_decision",
    "awaiting_approval", "report_ready", "run_failed", "run_finished",
]
EvidenceKind = Literal[
    "pollutant_ratio", "wind", "trajectory", "land_use", "fire", "traffic", "citizen_report",
    "neighbour_station", "timing", "regulation",
]

SOURCE_CATEGORIES: tuple[str, ...] = SourceCategory.__args__  # type: ignore[attr-defined]
POLLUTANTS: tuple[str, ...] = Pollutant.__args__  # type: ignore[attr-defined]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


def dump(obj: Any) -> Any:
    """JSON-ready dict with unset optional fields omitted (TS `?:`)."""
    if isinstance(obj, BaseModel):
        return obj.model_dump(mode="json", exclude_none=True)
    if isinstance(obj, list):
        return [dump(o) for o in obj]
    if isinstance(obj, dict):
        return {k: dump(v) for k, v in obj.items()}
    return obj


# ---------- §7.1 provenance
class Uncertainty(Model):
    kind: Literal["interval", "range", "strength", "quality"]
    low: float | None = None
    high: float | None = None
    level: Literal["low", "medium", "high"] | None = None
    note: str | None = None


class Provenance(Model):
    origin: Origin
    provider: str
    is_simulated: bool
    observed_at: str | None = None
    generated_at: str
    resolution: str
    averaging_period: str | None = None
    quality_score: float | None = None
    uncertainty: Uncertainty | None = None
    lineage: list[str] | None = None
    stale: bool | None = None


# ---------- GeoJSON (subset used by the contract)
class Polygon(Model):
    type: Literal["Polygon"]
    coordinates: list[list[list[float]]]


class Feature(BaseModel):
    model_config = ConfigDict(extra="allow")
    type: Literal["Feature"]
    geometry: dict[str, Any] | None
    properties: dict[str, Any] | None = None


class FeatureCollection(BaseModel):
    model_config = ConfigDict(extra="allow")
    type: Literal["FeatureCollection"]
    features: list[Feature]


# ---------- §7.3 types
class Ward(Model):
    id: str
    name: str
    centroid: tuple[float, float]
    population: int | None = None


class Naqi(Model):
    value: float
    band: NaqiBand
    dominant: Pollutant
    sufficient: bool
    sub_indices: dict[Pollutant, float]
    provenance: Provenance


class Station(Model):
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


class Reading(Model):
    station_id: str
    pollutant: Pollutant
    value: float
    unit: Literal["ug/m3", "mg/m3", "ppb"]
    provenance: Provenance


class Weather(Model):
    temp_c: float
    rh: float
    wind_speed_ms: float
    wind_dir_deg: float
    pressure_hpa: float | None = None
    blh_m: float | None = None
    precip_mm: float | None = None
    provenance: Provenance


class AirNowPlace(Model):
    ward_id: str
    name: str
    lat: float
    lng: float


class AirNow(Model):
    place: AirNowPlace
    naqi: Naqi
    readings: list[Reading]
    weather: Weather
    cigarettes_equiv: float | None = None


class Fire(Model):
    id: str
    lat: float
    lng: float
    detected_at: str
    frp: float | None = None
    confidence: str
    provenance: Provenance


class HotspotFactor(Model):
    name: str
    value: float
    weight: float


class SensitiveSite(Model):
    kind: Literal["school", "hospital"]
    name: str


class Hotspot(Model):
    id: str
    centroid: tuple[float, float]
    polygon: Polygon
    ward_ids: list[str]
    peak_pm25: float
    duration_h: float
    severity: Severity
    exposure_priority: float
    factors: list[HotspotFactor]
    sensitive_sites: list[SensitiveSite]
    provenance: Provenance


class ForecastPoint(Model):
    valid_at: str
    horizon_h: float
    p10: float
    p50: float
    p90: float
    cams: float | None = None
    persistence: float | None = None
    observed: float | None = None


class ForecastTarget(Model):
    kind: Literal["station", "ward"]
    id: str


class Driver(Model):
    feature: str
    impact: float


class Forecast(Model):
    target: ForecastTarget
    pollutant: Pollutant | Literal["naqi"]
    issued_at: str
    model_version: str
    points: list[ForecastPoint]
    drivers: list[Driver] | None = None
    provenance: Provenance


class Episode(Model):
    ward_id: str
    threshold: float
    probability: float
    start_at: str | None = None
    peak_at: str | None = None
    peak_value: float | None = None
    duration_h: float | None = None
    graded_stage: Literal["I", "II", "III", "IV"] | None = None
    provenance: Provenance


class PollutionEvent(Model):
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


class Evidence(Model):
    id: str
    kind: EvidenceKind
    summary: str
    value: float | None = None
    unit: str | None = None
    supports: list[SourceCategory]
    contradicts: list[SourceCategory]
    lat: float | None = None
    lng: float | None = None
    provenance: Provenance


class Hypothesis(Model):
    source: SourceCategory
    rank: int
    contribution_low: float
    contribution_high: float
    strength: Literal["low", "medium", "high"]
    evidence_for: list[str]
    evidence_against: list[str]
    missing: list[str]
    explanation: str | None = None


class Incident(Model):
    id: str
    kind: Literal["spike", "episode", "citizen", "fire"]
    ward_id: str
    lat: float
    lng: float
    pollutant: Pollutant
    peak_value: float
    detected_at: str
    status: IncidentStatus
    severity: Severity
    is_replay: bool
    investigation_id: str | None = None
    summary: str | None = None


class AgentStep(Model):
    seq: int
    agent: str
    kind: AgentStepKind
    tool: str | None = None
    input: Any | None = None
    output: Any | None = None
    ms: float | None = None
    ok: bool | None = None
    at: str


class Action(Model):
    id: str
    name: str
    targets: list[SourceCategory]
    effect_low: float
    effect_high: float
    cost_inr: float
    lead_time_h: float
    department: str
    is_assumption: Literal[True]
    note: str


class LowHigh(Model):
    low: float
    high: float


class PerAction(Model):
    action_id: str
    low: float
    high: float


class ScenarioResult(Model):
    baseline_pm25: float
    immediate: LowHigh
    forecast_impact: list[ForecastPoint]
    naqi_after: LowHigh
    per_action: list[PerAction]
    assumptions: list[str]


class GreedyComparison(Model):
    actions: list[str]
    reduction_mid: float


class Portfolio(Model):
    id: str
    incident_id: str
    budget_inr: float
    objective: Literal["reduction", "protected_exposure"]
    actions: list[str]
    total_cost_inr: float
    scenario: ScenarioResult
    method: Literal["lp", "greedy"]
    greedy_comparison: GreedyComparison | None = None


class Assignment(Model):
    id: str
    incident_id: str
    action_id: str
    department: str
    deadline: str
    status: Literal["pending", "in_progress", "done"]


class Verification(Model):
    incident_id: str
    method: Literal["did", "before_after", "weather_normalised"]
    treated_ward: str
    control_ward: str | None = None
    effect: float
    ci_low: float
    ci_high: float
    before: list[ForecastPoint]
    after: list[ForecastPoint]
    warnings: list[str]
    provenance: Provenance


class LangText(Model):
    """Record<Lang, string> — all three languages present."""
    en: str
    hi: str
    te: str


class Citation(Model):
    title: str
    url: str


class Report(Model):
    id: str
    incident_id: str
    markdown: str
    citations: list[Citation]
    alerts: LangText


class Investigation(Model):
    id: str
    incident_id: str
    status: Literal["running", "awaiting_approval", "finished", "failed"]
    steps: list[AgentStep]
    evidence: list[Evidence]
    hypotheses: list[Hypothesis]
    forecast: Forecast | None = None
    episode: Episode | None = None
    portfolios: list[Portfolio] | None = None
    report: Report | None = None


class IncidentDetail(Incident):
    """`Incident & { investigation?: Investigation }`."""
    investigation: Investigation | None = None


class VisionLabel(Model):
    label: str
    confidence: float


class CitizenReport(Model):
    id: str
    kind: Literal["burning", "dust", "smoke", "other"]
    lat: float
    lng: float
    photo_url: str | None = None
    text: str | None = None
    lang: Lang
    created_at: str
    status: Literal["received", "checked", "linked", "duplicate"]
    incident_id: str | None = None
    vision: VisionLabel | None = None
    duplicate_of: str | None = None


class Alert(Model):
    id: str
    audience: Literal["citizen", "authority"]
    ward_id: str
    kind: Literal["naqi", "episode", "hotspot", "festival", "school", "incident"]
    severity: Literal["info", "warning", "severe"]
    message: LangText
    created_at: str
    incident_id: str | None = None


class ModelMetricBaseline(Model):
    name: str
    value: float


class ModelMetric(Model):
    model: str
    version: str
    metric: str
    horizon_h: float | None = None
    value: float
    baseline: ModelMetricBaseline | None = None
    split: str
    computed_at: str


class SourceStatus(Model):
    provider: str
    last_success: str | None = None
    freshness_min: float | None = None
    is_simulated: bool
    licence: str
    ok: bool


class ReplayState(Model):
    active: bool
    episode_id: str | None = None
    clock: str | None = None
    step_h: float | None = None


class ApiErrorBody(Model):
    code: str
    message: str
    detail: Any | None = None


class ApiError(Model):
    error: ApiErrorBody


# ---------- request bodies (§8.2)
class ApproveRequest(Model):
    portfolio_id: str
    note: str | None = None


class DismissRequest(Model):
    reason: str


class AssignRequest(Model):
    portfolio_id: str


class SimulateRequest(Model):
    incident_id: str
    reductions: dict[SourceCategory, float] = Field(default_factory=dict)   # fraction 0–1 removed per source
    action_ids: list[str] | None = None                                        # additive: simulate catalogue actions


class ActionOverride(Model):
    id: str
    effect_low: float | None = Field(None, ge=0, le=1)
    effect_high: float | None = Field(None, ge=0, le=1)
    cost_inr: float | None = Field(None, gt=0)


class OptimiseRequest(Model):
    incident_id: str
    budget_inr: float = Field(gt=0)
    max_lead_time_h: float = Field(gt=0)
    objective: Literal["reduction", "protected_exposure"]
    actions_override: list[ActionOverride] | None = None     # additive (C's edited assumptions)


class AlertCreateRequest(Model):
    ward_id: str
    kind: Literal["naqi", "episode", "hotspot", "festival", "school", "incident"]
    severity: Literal["info", "warning", "severe"]
    message_en: str


class AskRequest(Model):
    question: str = Field(min_length=1, max_length=2000)
    lang: Lang
    ward_id: str | None = None


class PushSubscription(BaseModel):
    """Browser PushSubscription JSON (endpoint + keys); extra fields allowed."""
    model_config = ConfigDict(extra="allow")
    endpoint: str
    keys: dict[str, str] | None = None
