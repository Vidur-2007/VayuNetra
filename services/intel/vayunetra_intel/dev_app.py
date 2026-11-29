"""Standalone dev server for Part B:  uvicorn vayunetra_intel.dev_app:app --port 8001

Mounts `router` with CORS for the two Vite apps (:5173 citizen, :5174 authority) and the ApiError envelope.
At integration A's app mounts the same router instead; this file is not used there.
"""
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__, ports
from .ai import gateway
from .api import router
from .config import get_settings
from .errors import install

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

s = get_settings()
app = FastAPI(title="VayuNetra Intelligence (Part B)", version=__version__)
app.add_middleware(CORSMiddleware, allow_origins=s.origins, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
install(app)
app.include_router(router)
_subscriber = None


@app.on_event("startup")
def _load_persisted():
    from .persist import load_all
    from .store import store
    n = load_all(store)
    from .reports import load as load_reports
    load_reports(store)
    logging.getLogger("vayunetra.intel").info("loaded %d persisted incident(s)", n)


@app.on_event("startup")
def _start_subscriber():
    """PORTS_MODE=http: follow A's /api/stream so A's pollution_events open incidents (B5)."""
    global _subscriber
    if s.ports_mode == "http" and s.subscribe_data_stream:
        from .intake import StreamSubscriber
        _subscriber = StreamSubscriber().start()


@app.on_event("shutdown")
def _stop_subscriber():
    if _subscriber:
        _subscriber.stop()


@app.get("/api/health")
def health():
    """Dev-only health (A owns /api/health after integration)."""
    return {"ok": True, "service": "vayunetra-intel", "version": __version__, "ports_mode": s.ports_mode,
            "ai": gateway.status(), "port_functions": list(ports.PORT_FUNCTIONS),
            "data_stream": {"subscribed": bool(_subscriber), "events_handled": _subscriber.handled if _subscriber else 0}}
