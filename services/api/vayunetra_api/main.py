"""VayuNetra Data API (Part A). Run from services/api:  uvicorn vayunetra_api.main:app --port 8000"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi.middleware import SlowAPIASGIMiddleware

from . import __version__
from . import fixtures as fx
from . import integration
from .core import errors
from .core.config import get_settings
from .core.ratelimit import limiter
from .routers import air, analysis, cron, meta, ports, replay, stream

logging.basicConfig(level=logging.INFO, format='{"t":"%(asctime)s","lvl":"%(levelname)s","log":"%(name)s","msg":"%(message)s"}')
logging.getLogger("httpx").setLevel(logging.WARNING)  # its INFO lines carry full request URLs (and API keys in query strings)
log = logging.getLogger("vayunetra")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    for name in fx.FIXTURES:  # fail fast if a fixture drifted from the contract (live mode falls back to some)
        fx.load(name)
    log.info("VayuNetra Data API %s started in %s mode", __version__, settings.data_mode)
    if settings.data_mode == "live" and not settings.serverless:
        from . import persist, store
        from .engines import anomaly  # noqa: F401  (imports scikit-learn now, not on the first replay step)
        from .ingest import runner
        from .engines import model_metrics
        persist.submit("wards", persist.ward_rows())
        persist.submit("model_metrics", model_metrics.db_rows())
        if settings.enable_scheduler:
            runner.start(store.live)
    integration.start()
    if settings.serverless:     # Vercel: no scheduler or threads; load the shared state (serverless.py)
        from . import serverless
        if integration.mounted():
            serverless.install_intel_hooks()
        serverless.sync(force=True)
    yield
    integration.stop()
    if settings.data_mode == "live" and settings.enable_scheduler and not settings.serverless:
        from .ingest import runner
        runner.stop()


app = FastAPI(title="VayuNetra Data API", version=__version__, lifespan=lifespan,
              description="Part A: readings with provenance, Indian NAQI, forecasts, episodes, events, hotspots, replay.")
app.state.limiter = limiter
errors.install(app)
app.add_middleware(SlowAPIASGIMiddleware)


if get_settings().serverless:
    from starlette.concurrency import run_in_threadpool

    from . import serverless as _serverless
    _NO_SYNC = ("/api/cron/", "/api/refresh", "/api/stream", "/api/intel/stream")

    @app.middleware("http")
    async def _shared_state(request, call_next):
        """Serverless: pick up other instances' changes before answering (throttled; streams sync themselves)."""
        if not request.url.path.startswith(_NO_SYNC):
            await run_in_threadpool(_serverless.sync)
        return await call_next(request)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().origins, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])

for r in (meta.router, air.router, analysis.router, replay.router, stream.router, ports.router, cron.router):
    app.include_router(r)
integration.mount(app)  # I2: Part B's /api routes in the same app (PORTS_MODE=inproc)
integration.install_dev_routes(app)


@app.get("/", include_in_schema=False)
def root():
    return {"name": "VayuNetra Data API", "version": __version__, "docs": "/docs", "health": "/api/health"}
