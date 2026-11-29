"""Environment-based configuration (pydantic-settings). Values come from the environment or services/api/.env."""
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

API_DIR = Path(__file__).resolve().parents[2]  # services/api
REPO_DIR = API_DIR.parents[1]                  # repo root
DATA_DIR = REPO_DIR / "data"
FIXTURES_DIR = DATA_DIR / "fixtures"
REPLAY_DIR = DATA_DIR / "replay"
SNAPSHOTS_DIR = DATA_DIR / "snapshots"
GEO_DIR = DATA_DIR / "geo"
MODELS_DIR = REPO_DIR / "ml" / "models"
MIGRATIONS_DIR = REPO_DIR / "supabase" / "migrations"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(API_DIR / ".env"), extra="ignore")

    # fixtures = every endpoint served from data/fixtures (P0); live = ingestion + engines (P1 onwards)
    data_mode: Literal["fixtures", "live"] = "live"

    database_url: str = ""                  # Supabase Session pooler URI; empty = no database (fixtures mode)
    supabase_url: str = ""
    supabase_service_role_key: str = ""     # backend only

    openaq_api_key: str = ""
    firms_map_key: str = ""

    allowed_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:5174,http://127.0.0.1:5174"
    )
    rate_limit: str = "300/minute"
    enable_dev_routes: bool = True           # POST /api/dev/demo-reset (off in production)
    mount_intel: bool = True                 # integration I2: serve Part B in-process (MOUNT_INTEL=false to skip)
    enable_scheduler: bool = True           # live mode: ingest on start, then hourly
    sse_heartbeat_s: float = 15.0
    snapshot_cache_dir: str = str(API_DIR / ".cache" / "snapshots")  # last good provider responses (A3)

    # Serverless (Vercel): no scheduler and no background threads; instances share state through the app_state
    # table (supabase/migrations/0002_serverless.sql, serverless.py). Ingestion runs from /api/cron/refresh
    # (Vercel Cron, Authorization: Bearer CRON_SECRET) and /api/refresh (any visitor, only when data is stale).
    serverless: bool = False
    cron_secret: str = ""
    sync_interval_s: float = 3.0            # how often a request re-checks app_state versions
    refresh_after_min: float = 55.0         # /api/refresh re-ingests when the live snapshot is older than this
    sse_max_s: float = 270.0                # serverless: end SSE streams before the function time limit

    # Hyderabad demo bounding box (lng_min, lat_min, lng_max, lat_max)
    city_bbox: tuple[float, float, float, float] = (78.20, 17.20, 78.70, 17.60)

    @field_validator("supabase_url")
    @classmethod
    def _no_trailing_slash(cls, v: str) -> str:
        return v.strip().rstrip("/")

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
