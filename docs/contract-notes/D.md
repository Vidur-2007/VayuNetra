# Part D — Contract notes

No additive contract changes yet (D0.3 copied master §7.3 verbatim into `apps/web/src/contract/types.ts`).

## Decisions made without a spec answer (to revisit once A/B exist)

- **Demo auth.** The citizen route list (master §12.8) has no login screen, so D0.3 implements "demo auth" as a
  stable anonymous citizen id persisted to `localStorage` (`vn.citizenId`), not a full auth provider. If B's
  `/api/push/subscribe` or `/api/reports` end up needing a bearer token even for anonymous citizens, this will
  need a token exchange step — flagging for B's contract.
- **`/api/reports` body shape — resolved in D6.** `createReport` now always sends `multipart/form-data`
  (`kind`, `lat`, `lng`, `text`, `lang`, `consent`, `photo`), matching master §8.2 exactly. The mock
  handler (`mocks/index.ts`) reads the same `FormData` shape, so mock and hybrid/live take the same
  code path — nothing to special-case at D11.
- **Authority link before integration.** The landing's "Open the city map" primary action and the "Authority"
  portal card both route to `/authority` inside `apps/web`, rendering a placeholder page (master §3-SPEC-LAPTOP3
  explicitly allows this "until then" placeholder). At integration this route is superseded by the real mount
  of C's app at `/authority/` — this placeholder route should be deleted then, not merged into C's routing.
- **Two-origin dev mode.** `lib/api/client.ts` resolves `data`-service calls against `VITE_DATA_API` and
  `intel`-service calls against `VITE_INTEL_API` independently (both default to `localhost:8000`/`:8001`).
  No mismatches logged yet since A and B are not running — this section will fill in during D11 (hybrid
  against laptop 1's dev servers).

- **Web Push needs a VAPID public key from B.** `POST /api/push/subscribe` exists in `endpoints.ts`
  and the client-side flow (`lib/pwa/push.ts`) is fully wired (permission request, service worker
  push subscription, posting it to B), but there is no VAPID key yet. `VITE_VAPID_PUBLIC_KEY` is
  read from the env and the flow degrades to "permission granted, nothing subscribed" when it's
  unset, so nothing breaks today — just flagging that D11 needs B to hand over the public key (and
  presumably its corresponding private key stays server-side only, never in `.env.example`).

## D11 — hybrid mode (2026-11-29)

`apps/web/.env.local` set to `VITE_API_MODE=hybrid`, `VITE_DATA_API=http://127.0.0.1:8000/api`,
`VITE_INTEL_API=http://127.0.0.1:8001/api` (A and B run on this same machine in this environment,
not a separate laptop 1 — confirmed with the user). **Neither port 8000 nor 8001 is actually
listening yet** — A and B haven't been built/started in this environment this session, so there is
no real data to run the citizen path against yet.

What *was* verified: the hybrid-mode machinery itself, end to end. With both ports unreachable,
every live call (`/air/now`, `/forecast`, `/hotspots`) fails with a connection error, `shouldFallback`
in `lib/api/client.ts` correctly classifies that as a fallback case, each one transparently retries
through the mock router, the "mock data" badge appears, and My Air renders exactly as it does in
pure mock mode — no broken UI, no unhandled rejection. So the contract-mismatch logging this section
exists for has nothing to log yet; once A and B are actually running on this machine, re-run the
citizen path (onboarding → My Air → Alerts → Report → Ask) and log every mismatch here before
fixing it in the same commit.

## Routes D calls today

Data (A): `GET /meta/wards`, `GET /air/now`, `GET /air/wards`, `GET /forecast`, `GET /hotspots` (stub, returns `[]`), `GET /episodes` (stub, returns `[]`).
Intel (B): `GET /alerts`, `POST /push/subscribe`, `POST /reports` (multipart), `GET /reports`, `POST /assistant/ask` (SSE).

All verified in mock mode; hybrid-mode fallback verified as above. No contract mismatch has been
observed yet because no real server has been reachable to compare against.
