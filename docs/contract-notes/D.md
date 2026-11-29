# Part D — Contract notes

No additive contract changes yet (D0.3 copied master §7.3 verbatim into `apps/web/src/contract/types.ts`).

## Decisions made without a spec answer (to revisit once A/B exist)

- **Demo auth.** The citizen route list (master §12.8) has no login screen, so D0.3 implements "demo auth" as a
  stable anonymous citizen id persisted to `localStorage` (`vn.citizenId`), not a full auth provider. If B's
  `/api/push/subscribe` or `/api/reports` end up needing a bearer token even for anonymous citizens, this will
  need a token exchange step — flagging for B's contract.
- **`/api/reports` body shape.** Implemented as plain JSON (`{kind, lat, lng, text, lang, photo_url}`) rather
  than `multipart/form-data`, since camera capture (photo upload) is D6/Phase 2, not built yet. Master §8.2
  specifies multipart; the client (`lib/api/client.ts`) already passes `FormData` through untouched when given
  one, so switching `createReport` to build `FormData` once photo upload exists is a same-file change, not a
  contract change.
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

## Routes D calls today (mock mode only so far)

Data (A): `GET /meta/wards`, `GET /air/now`, `GET /air/wards`, `GET /forecast`, `GET /hotspots` (stub, returns `[]`), `GET /episodes` (stub, returns `[]`).
Intel (B): `GET /alerts`, `POST /push/subscribe`, `POST /reports`, `GET /reports`, `POST /assistant/ask` (SSE).

None of these have been checked against a real server yet — first real check happens at D11.
