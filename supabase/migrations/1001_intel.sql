-- VayuNetra Part B (AI Intelligence) — tables 1xxx (master §4.3, §9.1).
-- Applies on its own: no foreign keys to Part A's tables; A's rows (wards, stations, pollution_events, …)
-- are referenced by text id only. Idempotent (IF NOT EXISTS everywhere).

create extension if not exists vector;
create extension if not exists pgcrypto;

-- ---------- incidents and investigations
create table if not exists incidents (
  id                text primary key,
  kind              text not null check (kind in ('spike','episode','citizen','fire')),
  ward_id           text not null,                       -- A's wards.id (text, no FK)
  lat               double precision not null,
  lng               double precision not null,
  pollutant         text not null check (pollutant in ('pm25','pm10','no2','so2','co','o3','nh3')),
  peak_value        double precision not null,
  detected_at       timestamptz not null,
  status            text not null default 'detected' check (status in
                      ('detected','investigating','awaiting_approval','action_assigned','verifying','closed','dismissed')),
  severity          text not null check (severity in ('warning','severe','critical')),
  is_replay         boolean not null default false,
  investigation_id  text,
  summary           text,
  event_ids         text[] not null default '{}',          -- A's pollution_events.id merged into this incident
  dismiss_reason    text,
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now()
);
create index if not exists incidents_status_idx on incidents (status, detected_at desc);
create index if not exists incidents_dedupe_idx on incidents (ward_id, pollutant, detected_at desc);

create table if not exists investigations (
  id            text primary key,
  incident_id   text not null references incidents(id) on delete cascade,
  status        text not null default 'running' check (status in ('running','awaiting_approval','finished','failed')),
  thread_id     text,                                     -- LangGraph checkpoint thread
  forecast      jsonb,                                    -- Forecast snapshot used by the run
  episode       jsonb,                                    -- Episode snapshot used by the run
  verifier_loops integer not null default 0,
  error         text,
  started_at    timestamptz not null default now(),
  finished_at   timestamptz
);
create index if not exists investigations_incident_idx on investigations (incident_id, started_at desc);

create table if not exists agent_steps (
  investigation_id text not null references investigations(id) on delete cascade,
  seq              integer not null,
  agent            text not null,
  kind             text not null check (kind in ('step_started','tool_called','tool_result','finding','hypothesis_ranked',
                     'verifier_decision','awaiting_approval','report_ready','run_failed','run_finished')),
  tool             text,
  input            jsonb,
  output           jsonb,
  ms               double precision,
  ok               boolean,
  at               timestamptz not null default now(),
  primary key (investigation_id, seq)
);

-- ---------- evidence (measurement-bearing → full provenance columns, §9.1)
create table if not exists evidence (
  investigation_id text not null references investigations(id) on delete cascade,
  id               text not null,
  kind             text not null check (kind in ('pollutant_ratio','wind','trajectory','land_use','fire','traffic',
                     'citizen_report','neighbour_station','timing','regulation')),
  summary          text not null,
  value            double precision,
  unit             text,
  supports         text[] not null default '{}',
  contradicts      text[] not null default '{}',
  lat              double precision,
  lng              double precision,
  origin           text not null check (origin in ('observed','modelled','forecast','interpolated','simulated','replay')),
  provider         text not null,
  is_simulated     boolean not null default false,
  observed_at      timestamptz,
  generated_at     timestamptz not null default now(),
  resolution       text not null,
  averaging_period text,
  quality_score    double precision,
  unc_kind         text check (unc_kind in ('interval','range','strength','quality')),
  unc_low          double precision,
  unc_high         double precision,
  unc_level        text check (unc_level in ('low','medium','high')),
  unc_note         text,
  lineage          jsonb,
  stale            boolean,
  primary key (investigation_id, id)
);

create table if not exists hypotheses (
  investigation_id  text not null references investigations(id) on delete cascade,
  source            text not null check (source in ('traffic','construction_dust','industry','waste_burning',
                      'biomass_burning','road_dust','natural_dust','regional_transport','household','other')),
  rank              integer not null,
  contribution_low  double precision not null,
  contribution_high double precision not null,
  strength          text not null check (strength in ('low','medium','high')),
  evidence_for      text[] not null default '{}',
  evidence_against  text[] not null default '{}',
  missing           text[] not null default '{}',
  explanation       text,
  classifier_prob   double precision,
  evidence_score    double precision,
  shap_top          jsonb,
  primary key (investigation_id, source),
  check (contribution_low <= contribution_high)
);

-- ---------- mitigation
create table if not exists actions (
  id            text primary key,
  name          text not null,
  targets       text[] not null default '{}',
  effect_low    double precision not null,
  effect_high   double precision not null,
  cost_inr      double precision not null,
  lead_time_h   double precision not null,
  department    text not null,
  is_assumption boolean not null default true check (is_assumption),
  note          text not null,
  exclusive_group text,                                   -- optimiser exclusivity
  check (effect_low <= effect_high)
);

create table if not exists portfolios (
  id                text primary key,
  incident_id       text not null references incidents(id) on delete cascade,
  investigation_id  text references investigations(id) on delete set null,
  budget_inr        double precision not null,
  objective         text not null check (objective in ('reduction','protected_exposure')),
  actions           text[] not null,
  total_cost_inr    double precision not null,
  scenario          jsonb not null,                       -- ScenarioResult
  method            text not null check (method in ('lp','greedy')),
  greedy_comparison jsonb,
  approved_at       timestamptz,
  approval_note     text,
  created_at        timestamptz not null default now()
);
create index if not exists portfolios_incident_idx on portfolios (incident_id, created_at desc);

create table if not exists assignments (
  id           text primary key,
  incident_id  text not null references incidents(id) on delete cascade,
  portfolio_id text references portfolios(id) on delete set null,
  action_id    text not null,
  department   text not null,
  deadline     timestamptz not null,
  status       text not null default 'pending' check (status in ('pending','in_progress','done')),
  created_at   timestamptz not null default now()
);
create index if not exists assignments_incident_idx on assignments (incident_id);

-- ---------- verification (measurement-bearing → provenance columns)
create table if not exists verifications (
  incident_id      text primary key references incidents(id) on delete cascade,
  method           text not null check (method in ('did','before_after','weather_normalised')),
  treated_ward     text not null,
  control_ward     text,
  effect           double precision not null,
  ci_low           double precision not null,
  ci_high          double precision not null,
  before           jsonb not null,                        -- ForecastPoint[]
  after            jsonb not null,                        -- ForecastPoint[]
  warnings         text[] not null default '{}',
  origin           text not null check (origin in ('observed','modelled','forecast','interpolated','simulated','replay')),
  provider         text not null,
  is_simulated     boolean not null default false,
  observed_at      timestamptz,
  generated_at     timestamptz not null default now(),
  resolution       text not null,
  averaging_period text,
  quality_score    double precision,
  unc_kind         text,
  unc_low          double precision,
  unc_high         double precision,
  unc_level        text,
  unc_note         text,
  lineage          jsonb,
  stale            boolean
);

-- ---------- reports (approved plans + daily brief)
create table if not exists reports (
  id          text primary key,
  incident_id text not null,                              -- incidents.id, or a brief's context incident
  investigation_id text,                                  -- investigations.id for approved plans
  markdown    text not null,
  citations   jsonb not null default '[]',
  alerts      jsonb not null,                             -- Record<Lang, string>
  kind        text not null default 'plan' check (kind in ('plan','brief')),
  created_at  timestamptz not null default now()
);

-- ---------- citizen side
create table if not exists citizen_reports (
  id           text primary key,
  kind         text not null check (kind in ('burning','dust','smoke','other')),
  lat          double precision not null,
  lng          double precision not null,
  photo_url    text,
  photo_sha256 text,
  text         text,
  lang         text not null check (lang in ('en','hi','te')),
  created_at   timestamptz not null default now(),
  status       text not null default 'received' check (status in ('received','checked','linked','duplicate')),
  incident_id  text,
  vision_label text,
  vision_confidence double precision,
  duplicate_of text,
  consent      boolean not null check (consent)
);
create index if not exists citizen_reports_time_idx on citizen_reports (created_at desc);

create table if not exists alerts (
  id          text primary key,
  audience    text not null check (audience in ('citizen','authority')),
  ward_id     text not null,
  kind        text not null check (kind in ('naqi','episode','hotspot','festival','school','incident')),
  severity    text not null check (severity in ('info','warning','severe')),
  message     jsonb not null,                             -- Record<Lang, string>
  created_at  timestamptz not null default now(),
  incident_id text,
  pushed_at   timestamptz
);
create index if not exists alerts_ward_idx on alerts (ward_id, audience, created_at desc);

create table if not exists push_subscriptions (
  endpoint   text primary key,
  p256dh     text,
  auth       text,
  ward_id    text,
  lang       text check (lang in ('en','hi','te')),
  created_at timestamptz not null default now()
);

-- ---------- RAG (B12): 768-d Gemini embeddings, cosine
create table if not exists doc_chunks (
  id          bigserial primary key,
  doc_title   text not null,
  doc_url     text not null,
  chunk_index integer not null,
  content     text not null,
  tokens      integer,
  embedding   vector(768),
  created_at  timestamptz not null default now(),
  unique (doc_url, chunk_index)
);
create index if not exists doc_chunks_embedding_idx on doc_chunks using hnsw (embedding vector_cosine_ops);

-- ---------- LLM gateway (master §6.2): call log never stores prompts or keys
create table if not exists ai_calls (
  id            bigserial primary key,
  task          text not null,
  provider      text not null,
  model         text,
  latency_ms    integer not null default 0,
  ok            boolean not null,
  fallback_used boolean not null default false,
  cached        boolean not null default false,
  error_code    text,
  created_at    timestamptz not null default now()
);
create index if not exists ai_calls_task_idx on ai_calls (task, created_at desc);

create table if not exists ai_cache (
  key        text primary key,                            -- sha256(task + model chain + inputs)
  task       text not null,
  provider   text not null,
  response   jsonb not null,
  created_at timestamptz not null default now(),
  expires_at timestamptz                                  -- null = keep (DEMO_MODE warm cache)
);

create table if not exists intel_metrics (
  id             bigserial primary key,
  model          text not null,
  version        text not null,
  metric         text not null,
  horizon_h      double precision,
  value          double precision not null,
  baseline_name  text,
  baseline_value double precision,
  split          text not null,
  computed_at    timestamptz not null default now(),
  detail         text
);
create index if not exists intel_metrics_model_idx on intel_metrics (model, metric, computed_at desc);

-- ---------- LangGraph Postgres checkpointer (langgraph-checkpoint-postgres schema).
-- PostgresSaver.setup() is still called at startup; its migrations are idempotent against these tables.
create table if not exists checkpoint_migrations (v integer primary key);
create table if not exists checkpoints (
  thread_id            text not null,
  checkpoint_ns        text not null default '',
  checkpoint_id        text not null,
  parent_checkpoint_id text,
  type                 text,
  checkpoint           jsonb not null,
  metadata             jsonb not null default '{}',
  primary key (thread_id, checkpoint_ns, checkpoint_id)
);
create table if not exists checkpoint_blobs (
  thread_id     text not null,
  checkpoint_ns text not null default '',
  channel       text not null,
  version       text not null,
  type          text not null,
  blob          bytea,
  primary key (thread_id, checkpoint_ns, channel, version)
);
create table if not exists checkpoint_writes (
  thread_id     text not null,
  checkpoint_ns text not null default '',
  checkpoint_id text not null,
  task_id       text not null,
  idx           integer not null,
  channel       text not null,
  type          text,
  blob          bytea not null,
  task_path     text not null default '',
  primary key (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
);
create index if not exists checkpoints_thread_id_idx on checkpoints (thread_id);
create index if not exists checkpoint_blobs_thread_id_idx on checkpoint_blobs (thread_id);
create index if not exists checkpoint_writes_thread_id_idx on checkpoint_writes (thread_id);

-- ---------- updated_at trigger for incidents
create or replace function intel_touch_updated_at() returns trigger language plpgsql as $$
begin new.updated_at := now(); return new; end $$;
drop trigger if exists incidents_touch on incidents;
create trigger incidents_touch before update on incidents for each row execute function intel_touch_updated_at();

-- ---------- RLS: backend uses the service role; browsers never read B's tables directly
do $$
declare t text;
begin
  foreach t in array array['incidents','investigations','agent_steps','evidence','hypotheses','actions','portfolios',
    'assignments','verifications','reports','citizen_reports','alerts','push_subscriptions','doc_chunks','ai_calls',
    'ai_cache','intel_metrics','checkpoint_migrations','checkpoints','checkpoint_blobs','checkpoint_writes']
  loop
    execute format('alter table %I enable row level security', t);
  end loop;
end $$;
