#!/usr/bin/env bash
# Screenshots at 360 / 768 / 1440 with the Playwright CLI (master §12.10). Needs `npm run dev` on :5174.
# Usage: scripts/shots.sh <out-dir> <route> [route…]   e.g. scripts/shots.sh shots "" incident/inc_diwali_kkp forecast
# Env: MOCK_SPEED (optional, e.g. 8) · WAIT_MS (default 2500) — time to let data, map tiles and streams settle before each shot.
set -euo pipefail
OUT="$1"; shift
BASE="${BASE:-http://localhost:5174/authority}"
WAIT_MS="${WAIT_MS:-2500}"
S="vn-shots-$$"
CLI="npx playwright-cli -s=$S"
# The CLI occasionally fails a step while the browser daemon settles: retry each step up to 3 times.
run() { for _ in 1 2 3; do $CLI "$@" >/dev/null 2>&1 && return 0; sleep 1; done; $CLI "$@"; }
mkdir -p "$OUT"
run open "$BASE/sign-in"
run click "[data-testid=enter-authority]"
# MOCK_SPEED speeds up recorded agent streams (src/mocks/flags.ts).
[ -n "${MOCK_SPEED:-}" ] && run eval "() => localStorage.setItem('vn.mock.speed', '$MOCK_SPEED')"
for size in 360x780 768x1024 1440x900; do
  w="${size%x*}"; h="${size#*x}"
  run resize "$w" "$h"
  for r in "$@"; do
    run goto "$BASE/$r"
    run eval "() => new Promise(r => setTimeout(r, $WAIT_MS))"
    name="$(echo "${r:-map}" | tr '/?=&' '____')"
    run screenshot --filename "$OUT/$name-$w.png"
    echo "$OUT/$name-$w.png"
  done
done
run close || true
