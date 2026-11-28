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


@app.get("/api/health")
def health():
    """Dev-only health (A owns /api/health after integration)."""
    return {"ok": True, "service": "vayunetra-intel", "version": __version__, "ports_mode": s.ports_mode,
            "ai": gateway.status(), "port_functions": list(ports.PORT_FUNCTIONS)}
