"""Ingestion triggers for serverless mode (serverless.refresh). A long-running server ingests on its own scheduler,
so here both routes answer {"status": "not_serverless"}.

GET  /api/cron/refresh   Vercel Cron (vercel.json). Requires `Authorization: Bearer <CRON_SECRET>`; always ingests.
POST /api/refresh        Called by the web apps when a page opens. Ingests only when the live snapshot is older than
                         REFRESH_AFTER_MIN and nobody else is ingesting; otherwise answers at once. This keeps data
                         hourly on the Hobby plan, whose cron runs once a day.
Both are sync handlers (run in a worker thread), so the ingestion finishes even if the caller goes away.
"""
import hmac

from fastapi import APIRouter, Header

from .. import serverless
from ..core.config import get_settings
from ..core.errors import ApiException

router = APIRouter(prefix="/api", tags=["cron"])


@router.get("/cron/refresh")
def cron_refresh(authorization: str | None = Header(None)) -> dict:
    secret = get_settings().cron_secret
    if not secret or not hmac.compare_digest(authorization or "", f"Bearer {secret}"):
        raise ApiException(401, "unauthorized", "Cron requests need Authorization: Bearer <CRON_SECRET>")
    return serverless.refresh(force=True)


@router.post("/refresh")
def refresh_if_stale() -> dict:
    return serverless.refresh(force=False)
