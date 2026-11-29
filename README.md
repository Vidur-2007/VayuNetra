# VayuNetra — the eye on the air

AI-powered air-pollution monitoring, root-cause investigation and mitigation for Hyderabad.
One loop: **Monitor → Investigate → Predict → Mitigate → Verify** (master spec: `docs/specs/00-MASTER-SPEC.md`).

| Part | Folder | What |
|---|---|---|
| A · Data & ML | `services/api`, `ml`, `data` | readings with provenance, CPCB NAQI, forecasts, episodes, anomalies, hotspots, replay |
| B · AI Intelligence | `services/intel` | multi-agent investigation, attribution, optimiser, verification, alerts (served inside A's app) |
| C · Authority app | `apps/authority` | `/authority/` — City Map, Command Center, Forecast, Mitigation, Incidents, Trust |
| D · Citizen app | `apps/web` | `/` — landing, My Air, alerts, report and ask |

## Run it (Windows or macOS, Node ≥ 20, Python 3.11)

```bash
npm install            # both apps (workspaces)
npm run setup:api      # once: .venv with Python 3.11 + requirements-dev.txt (both services)
npm run dev            # backend :8000, citizen :5173, authority :5174
```
Open **http://localhost:5173** (citizen) and **http://localhost:5173/authority/** (authority). Everything is on one origin; `/api` goes to the combined backend.
Keys are optional (`services/api/.env`, `services/intel/.env`, see `.env.example`). Without them the app runs on CAMS, simulated sensors and deterministic text.

## Demo (master §13, replay mode)

```bash
.venv/Scripts/python services/api/scripts/demo_reset.py      # macOS: .venv/bin/python
```
This resets Parts A and B and starts the `diwali_2025` replay (real CPCB station data). Step it from the authority app, or with `POST /api/replay/step {"hours": 1}`.

## Tests

```bash
npm run test:api       # Part A + Part B (pytest)
npm run test:e2e       # cross-app demo path (Playwright: chromium, msedge, mobile-chrome)
npm run build          # both apps
```
Each app also has its own Playwright suite in mock mode (`npm run e2e -w apps/web`, `-w apps/authority`).

## Deploy (Vercel)

Both websites and the backend deploy as one Vercel project: `vercel.json`, `api/index.py` and the serverless mode of the backend. Steps, environment variables and limits: [docs/DEPLOY-VERCEL.md](docs/DEPLOY-VERCEL.md).
