// Shared contract — master spec §7, verbatim. snake_case fields. D's own copy (master §4.2); never import
// another part's copy. Additive changes only; log them in docs/contract-notes/D.md.
import type { Polygon } from 'geojson';

// ---------------------------------------------------------------- §7.1 Provenance

export type Origin = 'observed' | 'modelled' | 'forecast' | 'interpolated' | 'simulated' | 'replay';

export interface Uncertainty {
  kind: 'interval' | 'range' | 'strength' | 'quality';
  low?: number;
  high?: number;
  level?: 'low' | 'medium' | 'high';
  note?: string;
}

export interface Provenance {
  origin: Origin;
  provider: string; // 'openaq' | 'open-meteo-cams' | 'open-meteo-weather' | 'nasa-firms' | 'osm' | 'vayunetra-forecast@v1' | 'sensor-sim' | 'replay:diwali_2025' ...
  is_simulated: boolean;
  observed_at?: string; // ISO UTC
  generated_at: string; // ISO UTC
  resolution: string; // 'station' | 'grid-11km' | 'grid-1km' | 'ward' | 'city'
  averaging_period?: string; // '1h' | '8h' | '24h'
  quality_score?: number; // 0..1
  uncertainty?: Uncertainty;
  lineage?: string[];
  stale?: boolean; // served from snapshot
}

// ---------------------------------------------------------------- §7.3 Types

export type Pollutant = 'pm25' | 'pm10' | 'no2' | 'so2' | 'co' | 'o3' | 'nh3';
export type NaqiBand = 'good' | 'satisfactory' | 'moderate' | 'poor' | 'very_poor' | 'severe';
export type SourceCategory =
  | 'traffic'
  | 'construction_dust'
  | 'industry'
  | 'waste_burning'
  | 'biomass_burning'
  | 'road_dust'
  | 'natural_dust'
  | 'regional_transport'
  | 'household'
  | 'other';
export type IncidentStatus =
  | 'detected'
  | 'investigating'
  | 'awaiting_approval'
  | 'action_assigned'
  | 'verifying'
  | 'closed'
  | 'dismissed';
export type Lang = 'en' | 'hi' | 'te';

export interface Ward {
  id: string;
  name: string;
  centroid: [number, number];
  population?: number;
}

export interface Station {
  id: string;
  name: string;
  lat: number;
  lng: number;
  ward_id: string;
  kind: 'reference' | 'lowcost' | 'grid' | 'simulated';
  provider: string;
  is_simulated: boolean;
  health: 'ok' | 'stale' | 'flatline' | 'drift' | 'offline';
  naqi?: Naqi;
}

export interface Reading {
  station_id: string;
  pollutant: Pollutant;
  value: number;
  unit: 'ug/m3' | 'mg/m3' | 'ppb';
  provenance: Provenance;
}

export interface Naqi {
  value: number;
  band: NaqiBand;
  dominant: Pollutant;
  sufficient: boolean;
  sub_indices: Partial<Record<Pollutant, number>>;
  provenance: Provenance;
}

export interface Weather {
  temp_c: number;
  rh: number;
  wind_speed_ms: number;
  wind_dir_deg: number;
  pressure_hpa?: number;
  blh_m?: number;
  precip_mm?: number;
  provenance: Provenance;
}

export interface AirNow {
  place: { ward_id: string; name: string; lat: number; lng: number };
  naqi: Naqi;
  readings: Reading[];
  weather: Weather;
  cigarettes_equiv?: number;
}

export interface Fire {
  id: string;
  lat: number;
  lng: number;
  detected_at: string;
  frp?: number;
  confidence: string;
  provenance: Provenance;
}

export interface Hotspot {
  id: string;
  centroid: [number, number];
  polygon: Polygon;
  ward_ids: string[];
  peak_pm25: number;
  duration_h: number;
  severity: 'warning' | 'severe' | 'critical';
  exposure_priority: number;
  factors: { name: string; value: number; weight: number }[];
  sensitive_sites: { kind: 'school' | 'hospital'; name: string }[];
  provenance: Provenance;
}

export interface ForecastPoint {
  valid_at: string;
  horizon_h: number;
  p10: number;
  p50: number;
  p90: number;
  cams?: number;
  persistence?: number;
  observed?: number;
}

export interface Forecast {
  target: { kind: 'station' | 'ward'; id: string };
  pollutant: Pollutant | 'naqi';
  issued_at: string;
  model_version: string;
  points: ForecastPoint[];
  drivers?: { feature: string; impact: number }[];
  provenance: Provenance;
}

export interface Episode {
  ward_id: string;
  threshold: number;
  probability: number;
  start_at?: string;
  peak_at?: string;
  peak_value?: number;
  duration_h?: number;
  graded_stage?: 'I' | 'II' | 'III' | 'IV';
  provenance: Provenance;
}

export interface PollutionEvent {
  id: string;
  ward_id: string;
  lat: number;
  lng: number;
  pollutant: Pollutant;
  value: number;
  baseline: number;
  z: number;
  detected_at: string;
  station_ids: string[];
  severity: 'warning' | 'severe' | 'critical';
  is_replay: boolean;
}

export interface Evidence {
  id: string;
  kind:
    | 'pollutant_ratio'
    | 'wind'
    | 'trajectory'
    | 'land_use'
    | 'fire'
    | 'traffic'
    | 'citizen_report'
    | 'neighbour_station'
    | 'timing'
    | 'regulation';
  summary: string;
  value?: number;
  unit?: string;
  supports: SourceCategory[];
  contradicts: SourceCategory[];
  lat?: number;
  lng?: number;
  provenance: Provenance;
}

export interface Hypothesis {
  source: SourceCategory;
  rank: number;
  contribution_low: number;
  contribution_high: number;
  strength: 'low' | 'medium' | 'high';
  evidence_for: string[];
  evidence_against: string[];
  missing: string[];
  explanation?: string;
}

export interface Incident {
  id: string;
  kind: 'spike' | 'episode' | 'citizen' | 'fire';
  ward_id: string;
  lat: number;
  lng: number;
  pollutant: Pollutant;
  peak_value: number;
  detected_at: string;
  status: IncidentStatus;
  severity: 'warning' | 'severe' | 'critical';
  is_replay: boolean;
  investigation_id?: string;
  summary?: string;
}

export interface AgentStep {
  seq: number;
  agent: string;
  kind:
    | 'step_started'
    | 'tool_called'
    | 'tool_result'
    | 'finding'
    | 'hypothesis_ranked'
    | 'verifier_decision'
    | 'awaiting_approval'
    | 'report_ready'
    | 'run_failed'
    | 'run_finished';
  tool?: string;
  input?: unknown;
  output?: unknown;
  ms?: number;
  ok?: boolean;
  at: string;
}

export interface Action {
  id: string;
  name: string;
  targets: SourceCategory[];
  effect_low: number;
  effect_high: number;
  cost_inr: number;
  lead_time_h: number;
  department: string;
  is_assumption: true;
  note: string;
}

export interface ScenarioResult {
  baseline_pm25: number;
  immediate: { low: number; high: number };
  forecast_impact: ForecastPoint[];
  naqi_after: { low: number; high: number };
  per_action: { action_id: string; low: number; high: number }[];
  assumptions: string[];
}

export interface Portfolio {
  id: string;
  incident_id: string;
  budget_inr: number;
  objective: 'reduction' | 'protected_exposure';
  actions: string[];
  total_cost_inr: number;
  scenario: ScenarioResult;
  method: 'lp' | 'greedy';
  greedy_comparison?: { actions: string[]; reduction_mid: number };
}

export interface Assignment {
  id: string;
  incident_id: string;
  action_id: string;
  department: string;
  deadline: string;
  status: 'pending' | 'in_progress' | 'done';
}

export interface Verification {
  incident_id: string;
  method: 'did' | 'before_after' | 'weather_normalised';
  treated_ward: string;
  control_ward?: string;
  effect: number;
  ci_low: number;
  ci_high: number;
  before: ForecastPoint[];
  after: ForecastPoint[];
  warnings: string[];
  provenance: Provenance;
}

export interface Report {
  id: string;
  incident_id: string;
  markdown: string;
  citations: { title: string; url: string }[];
  alerts: Record<Lang, string>;
}

export interface Investigation {
  id: string;
  incident_id: string;
  status: 'running' | 'awaiting_approval' | 'finished' | 'failed';
  steps: AgentStep[];
  evidence: Evidence[];
  hypotheses: Hypothesis[];
  forecast?: Forecast;
  episode?: Episode;
  portfolios?: Portfolio[];
  report?: Report;
}

export interface CitizenReport {
  id: string;
  kind: 'burning' | 'dust' | 'smoke' | 'other';
  lat: number;
  lng: number;
  photo_url?: string;
  text?: string;
  lang: Lang;
  created_at: string;
  status: 'received' | 'checked' | 'linked' | 'duplicate';
  incident_id?: string;
  vision?: { label: string; confidence: number };
  duplicate_of?: string;
}

export interface Alert {
  id: string;
  audience: 'citizen' | 'authority';
  ward_id: string;
  kind: 'naqi' | 'episode' | 'hotspot' | 'festival' | 'school' | 'incident';
  severity: 'info' | 'warning' | 'severe';
  message: Record<Lang, string>;
  created_at: string;
  incident_id?: string;
}

export interface ModelMetric {
  model: string;
  version: string;
  metric: string;
  horizon_h?: number;
  value: number;
  baseline?: { name: string; value: number };
  split: string;
  computed_at: string;
}

export interface SourceStatus {
  provider: string;
  last_success?: string;
  freshness_min?: number;
  is_simulated: boolean;
  licence: string;
  ok: boolean;
}

export interface ReplayState {
  active: boolean;
  episode_id?: string;
  clock?: string;
  step_h?: number;
}

export interface ApiError {
  error: { code: string; message: string; detail?: unknown };
}
