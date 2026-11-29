"""Test harness: stub ports, temp SQLite, no LLM keys (providers are mocked at httpx.post), instant stub runs."""
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="vn-intel-test-")
os.environ.update(
    PORTS_MODE="stub", DATABASE_URL=f"sqlite:///{Path(TMP, 'test.db').as_posix()}", GEMINI_API_KEY="",
    GROQ_API_KEY="", DEMO_MODE="false", FORCE_FAIL_GEMINI="false", FORCE_FAIL_GROQ="false",
    AGENT_STEP_DELAY_S="0", RUN_INLINE="true", ENABLE_DEV_ROUTES="true", SSE_HEARTBEAT_S="15",
)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _test_vapid_pem() -> str:
    from py_vapid import Vapid02
    v = Vapid02()
    v.generate_keys()
    return v.private_pem().decode()


os.environ["VAPID_PRIVATE_KEY"] = _test_vapid_pem()          # never touch services/intel/.local in tests

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def app():
    from vayunetra_intel.dev_app import app
    return app


@pytest.fixture
def client(app):
    from vayunetra_intel.store import store
    with TestClient(app) as c:
        store.reset()           # after startup, which reloads incidents persisted by earlier tests
        yield c
    store.reset()
