-- VayuNetra · Part A core schema (master spec §9.1). Owner: Part A. Range 0001-0099 belongs to A; B uses 1001-1099.
-- Idempotent: safe to re-run. B's tables reference these rows by text id only (no cross-part foreign keys).
--
-- Provenance columns (master §7.1 / §9.1) on every measurement row:
--   origin, provider, is_simulated, observed_at, generated_at, resolution, averaging_period, quality_score,
--   unc_kind, unc_low, unc_high, unc_level, lineage (jsonb), stale
-- Geography columns are filled by ingestion with extensions.st_point(lng, lat, 4326)::geography.

create schema if not exists extensions;
create extension if not exists postgis with schema extensions;
create extension if not exists vector with schema extensions;   -- used by Part B (doc_chunks)
set search_path = public, extensions;

-- ---------------------------------------------------------------- reference data

create table if not exists wards (
  id          text primary key,
  name        text not null,
  zone        text,
  centroid    geography(Point, 4326) not null,
  geom        geometry(MultiPolygon, 4326),
  population  integer check (population is null or population >= 0),
  source      text not null default 'ghmc',
  updated_at  timestamptz not null default now()
);
create index if not exists wards_geom_gix on wards using gist (geom);

create table if not exists features (
  id          text primary key,                          -- e.g. 'osm:way/123'
  kind        text not null check (kind in ('roads_major','industrial','construction','school','hospital')),
  name        text,
  geom        geometry(Geometry, 4326) not null,
  ward_id     text references wards(id) on delete set null,
  props       jsonb not null default '{}'::jsonb,
  source      text not null default 'osm',
  fetched_at  timestamptz not null default now()
);
create index if not exists features_kind_idx on features (kind);
create index if not exists features_geom_gix on features using gist (geom);

create table if not exists stations (
  id            text primary key,
  name          text not null,
  lat           double precision not null check (lat between -90 and 90),
  lng           double precision not null check (lng between -180 and 180),
  geog          geography(Point, 4326),
  ward_id       text references wards(id) on delete set null,
  kind          text not null check (kind in ('reference','lowcost','grid','simulated')),
  provider      text not null,
  is_simulated  boolean not null default false,
  health        text not null default 'ok' check (health in ('ok','stale','flatline','drift','offline')),
  external_id   text,                                    -- provider's own id (OpenAQ location id, ...)
  meta          jsonb not null default '{}'::jsonb,
  first_seen    timestamptz not null default now(),
  last_seen     timestamptz,
  check (kind <> 'simulated' or is_simulated)
);
create index if not exists stations_geog_gix on stations using gist (geog);
create index if not exists stations_ward_idx on stations (ward_id);

-- ---------------------------------------------------------------- measurements (all with provenance)

create table if not exists readings (
  id                bigint generated always as identity primary key,
  station_id        text not null references stations(id) on delete cascade,
  pollutant         text not null check (pollutant in ('pm25','pm10','no2','so2','co','o3','nh3')),
  value             double precision not null check (value >= 0),
  unit              text not null check (unit in ('ug/m3','mg/m3','ppb')),
  origin            text not null check (origin in ('observed','modelled','forecast','interpolated','simulated','replay')),
  provider          text not null,
  is_simulated      boolean not null default false,
  observed_at       timestamptz not null,
  generated_at      timestamptz not null default now(),
  resolution        text not null default 'station',
  averaging_period  text default '1h',
  quality_score     real check (quality_score is null or quality_score between 0 and 1),
  unc_kind          text check (unc_kind in ('interval','range','strength','quality')),
  unc_low           double precision,
  unc_high          double precision,
  unc_level         text check (unc_level in ('low','medium','high')),
  lineage           jsonb not null default '[]'::jsonb,
  stale             boolean not null default false
);
create index if not exists readings_station_pollutant_time_idx on readings (station_id, pollutant, observed_at);
create unique index if not exists readings_dedupe_uix on readings (station_id, pollutant, observed_at, provider, origin);
create index if not exists readings_time_idx on readings (observed_at);

create table if not exists weather (
  id                bigint generated always as identity primary key,
  lat               double precision not null,
  lng               double precision not null,
  geog              geography(Point, 4326),
  cell_id           text,                                -- grid cell key, e.g. '17.40_78.45'
  temp_c            double precision,
  rh                double precision check (rh is null or rh between 0 and 100),
  wind_speed_ms     double precision check (wind_speed_ms is null or wind_speed_ms >= 0),
  wind_dir_deg      double precision check (wind_dir_deg is null or wind_dir_deg between 0 and 360),
  wind_u_ms         double precision,
  wind_v_ms         double precision,
  pressure_hpa      double precision,
  blh_m             double precision,
  precip_mm         double precision,
  origin            text not null check (origin in ('observed','modelled','forecast','interpolated','simulated','replay')),
  provider          text not null,
  is_simulated      boolean not null default false,
  observed_at       timestamptz not null,
  generated_at      timestamptz not null default now(),
  resolution        text not null default 'grid-11km',
  averaging_period  text default '1h',
  quality_score     real check (quality_score is null or quality_score between 0 and 1),
  unc_kind          text check (unc_kind in ('interval','range','strength','quality')),
  unc_low           double precision,
  unc_high          double precision,
  unc_level         text check (unc_level in ('low','medium','high')),
  lineage           jsonb not null default '[]'::jsonb,
  stale             boolean not null default false
);
create index if not exists weather_cell_time_idx on weather (cell_id, observed_at);
create unique index if not exists weather_dedupe_uix on weather (cell_id, observed_at, provider, origin);
create index if not exists weather_geog_gix on weather using gist (geog);

-- Gridded pollutant fields (CAMS via Open-Meteo, IDW grid): value per cell and hour
create table if not exists grid_values (
  id                bigint generated always as identity primary key,
  cell_id           text not null,
  lat               double precision not null,
  lng               double precision not null,
  variable          text not null,                       -- pollutant code, or 'aod' / 'dust'
  value             double precision not null,
  unit              text not null,
  origin            text not null check (origin in ('observed','modelled','forecast','interpolated','simulated','replay')),
  provider          text not null,
  is_simulated      boolean not null default false,
  observed_at       timestamptz not null,
  generated_at      timestamptz not null default now(),
  resolution        text not null,
  averaging_period  text default '1h',
  quality_score     real check (quality_score is null or quality_score between 0 and 1),
  unc_kind          text check (unc_kind in ('interval','range','strength','quality')),
  unc_low           double precision,
  unc_high          double precision,
  unc_level         text check (unc_level in ('low','medium','high')),
  lineage           jsonb not null default '[]'::jsonb,
  stale             boolean not null default false
);
create unique index if not exists grid_values_dedupe_uix on grid_values (cell_id, variable, observed_at, provider, origin);
create index if not exists grid_values_var_time_idx on grid_values (variable, observed_at);

create table if not exists fires (
  id                text primary key,                    -- provider id or hash of (lat, lng, detected_at)
  lat               double precision not null,
  lng               double precision not null,
  geog              geography(Point, 4326),
  detected_at       timestamptz not null,
  frp               double precision,
  confidence        text not null,
  satellite         text,
  origin            text not null default 'observed' check (origin in ('observed','modelled','forecast','interpolated','simulated','replay')),
  provider          text not null default 'nasa-firms',
  is_simulated      boolean not null default false,
  observed_at       timestamptz,
  generated_at      timestamptz not null default now(),
  resolution        text not null default 'point-375m',
  averaging_period  text,
  quality_score     real check (quality_score is null or quality_score between 0 and 1),
  unc_kind          text check (unc_kind in ('interval','range','strength','quality')),
  unc_low           double precision,
  unc_high          double precision,
  unc_level         text check (unc_level in ('low','medium','high')),
  lineage           jsonb not null default '[]'::jsonb,
  stale             boolean not null default false
);
create index if not exists fires_time_idx on fires (detected_at);
create index if not exists fires_geog_gix on fires using gist (geog);

create table if not exists naqi_hourly (
  id                bigint generated always as identity primary key,
  target_kind       text not null check (target_kind in ('station','ward','city')),
  target_id         text not null,
  value             integer not null check (value between 0 and 500),
  band              text not null check (band in ('good','satisfactory','moderate','poor','very_poor','severe')),
  dominant          text not null check (dominant in ('pm25','pm10','no2','so2','co','o3','nh3')),
  sufficient        boolean not null,
  sub_indices       jsonb not null default '{}'::jsonb,
  origin            text not null check (origin in ('observed','modelled','forecast','interpolated','simulated','replay')),
  provider          text not null,
  is_simulated      boolean not null default false,
  observed_at       timestamptz not null,
  generated_at      timestamptz not null default now(),
  resolution        text not null,
  averaging_period  text default '24h',
  quality_score     real check (quality_score is null or quality_score between 0 and 1),
  unc_kind          text check (unc_kind in ('interval','range','strength','quality')),
  unc_low           double precision,
  unc_high          double precision,
  unc_level         text check (unc_level in ('low','medium','high')),
  lineage           jsonb not null default '[]'::jsonb,
  stale             boolean not null default false
);
create unique index if not exists naqi_hourly_dedupe_uix on naqi_hourly (target_kind, target_id, observed_at, origin);
create index if not exists naqi_hourly_target_time_idx on naqi_hourly (target_kind, target_id, observed_at desc);

create table if not exists forecasts (
  id                bigint generated always as identity primary key,
  target_kind       text not null check (target_kind in ('station','ward')),
  target_id         text not null,
  pollutant         text not null check (pollutant in ('pm25','pm10','no2','so2','co','o3','nh3','naqi')),
  issued_at         timestamptz not null,
  model_version     text not null,
  points            jsonb not null,                      -- ForecastPoint[]
  drivers           jsonb,                               -- { feature, impact }[]
  origin            text not null default 'forecast' check (origin in ('observed','modelled','forecast','interpolated','simulated','replay')),
  provider          text not null,
  is_simulated      boolean not null default false,
  observed_at       timestamptz,
  generated_at      timestamptz not null default now(),
  resolution        text not null,
  averaging_period  text default '1h',
  quality_score     real check (quality_score is null or quality_score between 0 and 1),
  unc_kind          text default 'interval' check (unc_kind in ('interval','range','strength','quality')),
  unc_low           double precision,
  unc_high          double precision,
  unc_level         text check (unc_level in ('low','medium','high')),
  lineage           jsonb not null default '[]'::jsonb,
  stale             boolean not null default false
);
create index if not exists forecasts_target_idx on forecasts (target_kind, target_id, pollutant, issued_at desc);

create table if not exists episodes (
  id                bigint generated always as identity primary key,
  ward_id           text not null references wards(id) on delete cascade,
  issued_at         timestamptz not null,
  threshold         double precision not null,
  probability       double precision not null check (probability between 0 and 1),
  start_at          timestamptz,
  peak_at           timestamptz,
  peak_value        double precision,
  duration_h        double precision,
  graded_stage      text check (graded_stage in ('I','II','III','IV')),
  origin            text not null default 'forecast' check (origin in ('observed','modelled','forecast','interpolated','simulated','replay')),
  provider          text not null,
  is_simulated      boolean not null default false,
  observed_at       timestamptz,
  generated_at      timestamptz not null default now(),
  resolution        text not null default 'ward',
  averaging_period  text,
  quality_score     real check (quality_score is null or quality_score between 0 and 1),
  unc_kind          text check (unc_kind in ('interval','range','strength','quality')),
  unc_low           double precision,
  unc_high          double precision,
  unc_level         text check (unc_level in ('low','medium','high')),
  lineage           jsonb not null default '[]'::jsonb,
  stale             boolean not null default false
);
create index if not exists episodes_ward_time_idx on episodes (ward_id, issued_at desc);

create table if not exists hotspots (
  id                 text primary key,
  centroid           geography(Point, 4326) not null,
  polygon            geometry(Polygon, 4326) not null,
  ward_ids           text[] not null default '{}',
  peak_pm25          double precision not null,
  duration_h         double precision not null,
  severity           text not null check (severity in ('warning','severe','critical')),
  exposure_priority  double precision not null,
  factors            jsonb not null default '[]'::jsonb,   -- { name, value, weight }[]
  sensitive_sites    jsonb not null default '[]'::jsonb,   -- { kind, name }[]
  detected_at        timestamptz not null,
  active             boolean not null default true,
  origin             text not null default 'interpolated' check (origin in ('observed','modelled','forecast','interpolated','simulated','replay')),
  provider           text not null,
  is_simulated       boolean not null default false,
  observed_at        timestamptz,
  generated_at       timestamptz not null default now(),
  resolution         text not null default 'grid-1km',
  averaging_period   text default '1h',
  quality_score      real check (quality_score is null or quality_score between 0 and 1),
  unc_kind           text check (unc_kind in ('interval','range','strength','quality')),
  unc_low            double precision,
  unc_high           double precision,
  unc_level          text check (unc_level in ('low','medium','high')),
  lineage            jsonb not null default '[]'::jsonb,
  stale              boolean not null default false
);
create index if not exists hotspots_active_idx on hotspots (active, detected_at desc);
create index if not exists hotspots_polygon_gix on hotspots using gist (polygon);

-- ---------------------------------------------------------------- events, evaluation, replay, snapshots

create table if not exists pollution_events (
  id           text primary key,
  ward_id      text not null references wards(id) on delete cascade,
  lat          double precision not null,
  lng          double precision not null,
  pollutant    text not null check (pollutant in ('pm25','pm10','no2','so2','co','o3','nh3')),
  value        double precision not null,
  baseline     double precision not null,
  z            double precision not null,
  detected_at  timestamptz not null,
  station_ids  text[] not null default '{}',
  severity     text not null check (severity in ('warning','severe','critical')),
  is_replay    boolean not null default false,
  method       jsonb not null default '{}'::jsonb,         -- detector details (robust z, isolation forest score, agreeing sources)
  created_at   timestamptz not null default now()
);
create index if not exists pollution_events_time_idx on pollution_events (detected_at desc);
create index if not exists pollution_events_ward_idx on pollution_events (ward_id, pollutant, detected_at desc);

create table if not exists model_metrics (
  id              bigint generated always as identity primary key,
  model           text not null,
  version         text not null,
  metric          text not null,
  horizon_h       double precision,
  value           double precision not null,
  baseline_name   text,
  baseline_value  double precision,
  split           text not null,
  scope           text,                                  -- station / ward id when the metric is per target
  computed_at     timestamptz not null default now()
);
create index if not exists model_metrics_model_idx on model_metrics (model, version, metric, horizon_h);

create table if not exists replay_state (
  id          smallint primary key default 1 check (id = 1),   -- singleton row
  active      boolean not null default false,
  episode_id  text,
  clock       timestamptz,
  step_h      double precision,
  updated_at  timestamptz not null default now()
);
insert into replay_state (id, active) values (1, false) on conflict (id) do nothing;

create table if not exists snapshots (
  provider    text not null,
  key         text not null,                             -- request identity, e.g. 'cams:hyderabad:pm25'
  payload     jsonb not null,
  fetched_at  timestamptz not null default now(),
  primary key (provider, key)
);

-- ---------------------------------------------------------------- access
-- The API uses the service role (bypasses RLS). Clients never read these tables directly.
do $$ declare t text; begin
  foreach t in array array['wards','features','stations','readings','weather','grid_values','fires','naqi_hourly',
                           'forecasts','episodes','hotspots','pollution_events','model_metrics','replay_state','snapshots'] loop
    execute format('alter table %I enable row level security', t);
  end loop;
end $$;
