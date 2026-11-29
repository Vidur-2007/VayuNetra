-- VayuNetra serverless deployment (Vercel): shared state between short-lived function instances.
-- Idempotent. Used only when SERVERLESS=true (services/api/vayunetra_api/serverless.py); local development
-- with one long-running process never reads or writes it.
--
--   key 'live'      -> data: the processed live store after the latest ingestion (zlib-compressed pickle)
--   key 'replay'    -> data: the shared replay state {active, episode_id, clock, step_h} as JSON
--   key 'intel'     -> version only: bumped whenever Part B saves incidents / investigations / alerts
--   key 'lease:*'   -> data: holder id; who is running the ingestion or driving an investigation right now
--                      (a lease whose updated_at is older than its timeout is free again)

create table if not exists app_state (
  key         text primary key,
  version     bigint not null default 0,
  data        bytea,
  updated_at  timestamptz not null default now()
);
