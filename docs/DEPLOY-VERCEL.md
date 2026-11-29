# Deploying VayuNetra on Vercel

Everything runs on one Vercel project. The two websites and the backend share one domain:

| URL | What | From |
|---|---|---|
| `/` | Citizen site and app (`/app/*`) | `apps/web`, static |
| `/authority/` | Authority app | `apps/authority`, static |
| `/api/*` | Backend: Part A data + Part B intelligence | `api/index.py`, one Python function |

Supabase stays the database. Nothing else needs hosting.

## One-time setup

### 1. Add the shared-state table to Supabase

The serverless backend keeps its shared state in one new table, `app_state` (`supabase/migrations/0002_serverless.sql`). From the repo root, with `DATABASE_URL` set to your Supabase connection string:

```
.venv/Scripts/python services/api/scripts/apply_migrations.py
```

It only creates the table if it is missing; existing data is untouched.

### 2. Import the project in Vercel

1. In Vercel, choose **Add New → Project** and import the GitHub repository.
2. Keep the **Root Directory** as the repository root.
3. Set **Application Preset** to **Other**. Vercel may guess "Python" from `requirements.txt` and warn about a configuration mismatch; that preset would serve only the backend.
4. Leave the build settings alone. `vercel.json` sets the build command, the output folder, the Python function, the routes and the cron job. `.vercelignore` keeps tests, docs and training files out of the upload.

### 3. Add the environment variables

Add these under **Settings → Environment Variables** (Production). Copy the values from your local `services/api/.env` and `services/intel/.env`. Never commit them.

| Variable | Notes |
|---|---|
| `DATABASE_URL` | Supabase connection string. Use the **transaction pooler** (port 6543) for serverless; the session pooler also works. |
| `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` | Also used for citizen report photos (Supabase Storage). |
| `OPENAQ_API_KEY`, `FIRMS_MAP_KEY` | Ground stations and fires. |
| `GEMINI_API_KEY`, `GROQ_API_KEY` | AI agents. Without them, the deterministic fallbacks are used. |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` | **Required for push alerts.** Without them, every instance would make its own key and subscriptions would break. |
| `VAPID_SUBJECT` | Must start with `mailto:` or `https://`, for example `mailto:you@example.org`, or every push fails. |
| `CRON_SECRET` | Any long random string. Vercel sends it with the daily cron call. |
| `ALLOWED_ORIGINS` | `https://<your-project>.vercel.app` (add custom domains, comma-separated). |
| `ENABLE_DEV_ROUTES` | `true` keeps the demo controls (demo reset, inject event). Set `false` for a public site: those routes have no login. |

`api/index.py` sets the serverless defaults (`SERVERLESS=true`, no scheduler, `/tmp` for scratch files). You do not need to add them.

### 4. Deploy

Deploy from the Vercel dashboard, or push to the branch Vercel watches. The first page visit starts the first data ingestion (about a minute in the background). You can also start it yourself:

```
curl -H "Authorization: Bearer <CRON_SECRET>" https://<your-project>.vercel.app/api/cron/refresh
```

## Check after deploying

- `https://<your-project>.vercel.app/api/health` returns `"ok": true`.
- The citizen home page shows a real worst ward, and the "Your street" map draws the ward boundaries.
- `/authority/` opens; the City Map shows live wards.
- In the authority app, start the Diwali replay and step it. When an incident opens, open it in the Command Center: the agent steps stream in, and approval works.

## How it works on Vercel

A normal server keeps everything in memory and does background work on timers. A Vercel function only runs while it answers a request, and many copies can run at once. So in serverless mode:

- **Live data.** Ingestion runs inside a request:
  - `GET /api/cron/refresh`: the Vercel cron job, once a day on the Hobby plan.
  - `POST /api/refresh`: sent by the web apps whenever a page opens. It does nothing unless the data is over an hour old, so the data stays hourly whenever people use the site.

  The processed result is saved to `app_state` as a snapshot, and every function instance loads the newest one.
- **Investigations.** A new investigation is recorded, then run by the first request that opens its live feed (or by the next ingestion). Everyone else watching reads the same steps from the database. If a run is cut off by the time limit, it continues from its saved LangGraph checkpoint the next time it is opened. Approving resumes the run inside the approve request.
- **Replay.** The replay is one shared demo. Its clock is stored in `app_state`, and every instance rebuilds the same replay from the bundled episode file.
- **Locks.** Short leases in `app_state` make sure only one request ingests, and only one request runs each investigation, at a time.

Local development is unchanged: `npm run dev` runs one long-lived process with the scheduler, exactly as before.

## Limits to know

- **Hobby plan.**
  - Functions stop after 300 s; the backend ends its live streams before that and the browser reconnects on its own.
  - Cron runs once a day; data stays hourly through page visits, but it will not refresh while nobody visits.
  - Pro allows hourly cron: change `"schedule"` in `vercel.json` to `"7 * * * *"`.
- **Cold starts.** The first request to a new instance loads the ML libraries and the shared snapshot, which takes a few seconds.
- **Function size.**
  - The backend has to fit Vercel's 500 MB Python limit; with the trimmed `requirements.txt` it is about 480 MB.
  - Production omits pyarrow, test tools and the GPU build of XGBoost (it uses `xgboost-cpu`).
  - Local development installs the full `requirements-dev.txt`.
  - Before adding a large Python dependency, check the size.

## Files involved

| File | Role |
|---|---|
| `vercel.json` | Build, function config, routes, cron. |
| `scripts/vercel-build.mjs` | Builds both apps into one output folder. |
| `api/index.py` | The Python function entry point. |
| `requirements.txt` / `requirements-dev.txt` | Production (pinned, trimmed) / local development. |
| `supabase/migrations/0002_serverless.sql` | The `app_state` table. |
| `services/api/vayunetra_api/serverless.py` | Shared state, snapshots, leases, refresh. |
| `services/api/vayunetra_api/routers/cron.py` | `/api/cron/refresh`, `/api/refresh`. |
| `services/intel/vayunetra_intel/shared.py` | Part B's side: reload, leases, notifications. |
| `services/intel/vayunetra_intel/agents/runs.py` | Driving investigations without background threads. |
| `data/history/era5_points.csv.gz` | Copy of the one parquet file read at runtime (no pyarrow). Rebuild it with `services/api/scripts/export_runtime_history.py`. |
