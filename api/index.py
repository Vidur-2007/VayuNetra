"""Vercel Python function: the combined VayuNetra backend (Part A + Part B in-process) as one ASGI app.

vercel.json rewrites /api/<path> here as /api/index?__vn_path=<path>. Whether the platform hands the app the
original URL or the rewritten one, `app` below serves the original /api/<path>.
Environment (Vercel project settings): DATABASE_URL, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, OPENAQ_API_KEY,
FIRMS_MAP_KEY, GEMINI_API_KEY, GROQ_API_KEY, VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY, CRON_SECRET, ALLOWED_ORIGINS
(see docs/DEPLOY-VERCEL.md). Serverless defaults are set here; any of them can be overridden there.
"""
import os
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT / "services" / "api", ROOT / "services" / "intel"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

for k, v in {
    "SERVERLESS": "true",                       # vayunetra_api/serverless.py, vayunetra_intel/shared.py
    "PORTS_MODE": "inproc",
    "ENABLE_SCHEDULER": "false",
    "AGENT_STEP_DELAY_S": "0.1",
    "SNAPSHOT_CACHE_DIR": "/tmp/vayunetra/snapshots",   # only /tmp is writable on Vercel
    "VAYUNETRA_LOCAL_DIR": "/tmp/vayunetra/intel",
}.items():
    os.environ.setdefault(k, v)

from vayunetra_api.main import app as _api  # noqa: E402

PATH_PARAM = "__vn_path"
_lifespan_seen = False
_started = False
_start_lock = None
_lifespan_cm = None


async def _ensure_started() -> None:
    """If the platform never sends ASGI lifespan events, run the app's startup once, on the first request
    (concurrent first requests wait for it)."""
    global _started, _start_lock, _lifespan_cm
    if _lifespan_seen or _started:
        return
    import asyncio
    if _start_lock is None:
        _start_lock = asyncio.Lock()
    async with _start_lock:
        if _lifespan_seen or _started:
            return
        _lifespan_cm = _api.router.lifespan_context(_api)
        await _lifespan_cm.__aenter__()    # kept open for the life of the instance
        _started = True


async def app(scope, receive, send):
    """Restore /api/<path> when the request arrives as the rewrite target."""
    global _lifespan_seen
    if scope["type"] == "lifespan":
        _lifespan_seen = True
        await _api(scope, receive, send)
        return
    await _ensure_started()
    if scope["type"] in ("http", "websocket") and scope.get("path", "").rstrip("/") in ("/api/index", "/api/index.py"):
        query = parse_qsl(scope.get("query_string", b"").decode("latin-1"), keep_blank_values=True)
        path = next((v for k, v in query if k == PATH_PARAM), None)
        if path is not None:
            rest = urlencode([(k, v) for k, v in query if k != PATH_PARAM])
            scope = {**scope, "path": "/api/" + path.lstrip("/"), "raw_path": ("/api/" + path.lstrip("/")).encode(),
                     "query_string": rest.encode("latin-1")}
    elif scope["type"] == "http" and scope.get("query_string"):
        query = parse_qsl(scope["query_string"].decode("latin-1"), keep_blank_values=True)
        if any(k == PATH_PARAM for k, _ in query):
            scope = {**scope, "query_string": urlencode([(k, v) for k, v in query if k != PATH_PARAM]).encode("latin-1")}
    await _api(scope, receive, send)
