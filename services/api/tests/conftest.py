"""Test harness: fixtures mode, no database, no scheduler, generous rate limit. Never calls live services."""
import os
import tempfile

os.environ.update(MOUNT_INTEL="false", DATA_MODE="fixtures", DATABASE_URL="", ENABLE_SCHEDULER="false", RATE_LIMIT="100000/minute",
                  SSE_HEARTBEAT_S="15", SNAPSHOT_CACHE_DIR=tempfile.mkdtemp(prefix="vn-snap-"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def client():
    from vayunetra_api.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def _clean_replay():
    from vayunetra_api import replay
    replay.reset()
    yield
    replay.reset()
