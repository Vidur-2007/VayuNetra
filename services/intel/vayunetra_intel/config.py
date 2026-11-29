"""Environment configuration for Part B (pydantic-settings). Names only live in .env.example; values never in git."""
import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PKG_DIR = Path(__file__).resolve().parent             # services/intel/vayunetra_intel
INTEL_DIR = PKG_DIR.parent                             # services/intel
REPO_DIR = INTEL_DIR.parents[1]                        # repo root
DATA_DIR = REPO_DIR / "data"
FIXTURES_DIR = INTEL_DIR / "fixtures"
# gitignored: SQLite db, uploads, dev VAPID key. VAYUNETRA_LOCAL_DIR moves it (Vercel: only /tmp is writable).
LOCAL_DIR = Path(os.environ.get("VAYUNETRA_LOCAL_DIR") or INTEL_DIR / ".local")
SQLITE_URL = f"sqlite:///{(LOCAL_DIR / 'intel.db').as_posix()}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(INTEL_DIR / ".env"), extra="ignore")

    # ports (master §4.1)
    ports_mode: Literal["stub", "http", "inproc"] = "stub"
    data_api_url: str = "http://127.0.0.1:8000/api"   # 127.0.0.1: localhost is slow on Windows
    data_api_timeout_s: float = 8.0
    subscribe_data_stream: bool = True    # http mode: follow A's /api/stream for pollution_event

    # database — empty = local SQLite; Postgres schema comes from supabase/migrations/10xx_*
    database_url: str = ""
    supabase_url: str = ""
    supabase_service_role_key: str = ""

    # LLM gateway (master §6.2)
    gemini_api_key: str = ""
    gemini_model_main: str = "gemini-flash-latest"
    gemini_model_lite: str = "gemini-flash-lite-latest"
    groq_api_key: str = ""
    groq_model_main: str = "openai/gpt-oss-120b"
    groq_model_small: str = "openai/gpt-oss-20b"
    ai_timeout_s: float = 12.0
    ai_cache_ttl_h: float = 24.0
    demo_mode: bool = False
    force_fail_gemini: bool = False
    force_fail_groq: bool = False

    # Langfuse tracing (B20, optional; metadata only unless capture_io)
    langfuse_enabled: bool = False
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"
    langfuse_capture_io: bool = False

    # web push (B13)
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:admin@example.org"

    # server
    allowed_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174"
    )
    enable_dev_routes: bool = True        # /api/intel/dev/* — off in production
    sse_heartbeat_s: float = 15.0
    agent_step_delay_s: float = 0.25      # demo pacing between agent steps (0 in tests); never changes results
    run_inline: bool = False              # run investigations in the request thread (tests)
    # Serverless (Vercel, set by api/index.py): no background run threads. A new investigation is driven by the
    # first request that streams it (or by the ingestion cron); approvals resume inline. Others follow from the DB.
    serverless: bool = False
    sse_max_s: float = 270.0              # serverless: end SSE streams before the function time limit

    @field_validator("database_url")
    @classmethod
    def _empty_means_sqlite(cls, v: str) -> str:
        return v.strip() or SQLITE_URL

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
