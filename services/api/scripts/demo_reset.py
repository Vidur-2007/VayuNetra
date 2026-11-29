"""A-P3: reset Part A for the demo (master §13: replay mode, cold start).

  1. warm snapshots   fetch every keyed provider once; each good response is saved to the runtime cache and copied
                      to the committed golden set data/snapshots/, so even a fresh clone with no network answers
                      (rows marked stale)
  2. replay data      make sure data/replay/diwali_2025.json.gz exists (built from data/history if missing)
  3. replay state     if the API is running: POST /api/dev/demo-reset (stops the replay; in the integrated app
                      also restores Part B's demo seed and removes earlier replay incidents), then start diwali_2025;
                      the replay_state row is reset too when a database is configured

Usage (from services/api):  .venv/Scripts/python scripts/demo_reset.py [--api http://127.0.0.1:8000] [--no-warm]
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vayunetra_api import persist, replay, store  # noqa: E402
from vayunetra_api.core.config import SNAPSHOTS_DIR, get_settings  # noqa: E402
from vayunetra_api.ingest import http as ingest_http  # noqa: E402
from vayunetra_api.ingest import runner  # noqa: E402

EPISODE = "diwali_2025"


def warm() -> None:
    st = store.Store("warm")
    runner.ingest_open_meteo(st)
    runner.ingest_openaq(st)
    runner.ingest_firms(st, days=2)
    cache = Path(get_settings().snapshot_cache_dir)
    copied = 0
    for src in cache.rglob("*.json"):
        if src.parent.name == "openaq" and src.name.startswith("hours-"):
            continue  # per-sensor history pages are large and short-lived; the station list is enough offline
        dst = SNAPSHOTS_DIR / src.relative_to(cache)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        copied += 1
    for p, s_ in sorted(st.status.items()):
        print(f"  {p:20s} ok={s_.ok} last_success={s_.last_success}")
    print(f"  {copied} golden snapshot(s) in {SNAPSHOTS_DIR}")


def ensure_replay() -> None:
    if replay.built(EPISODE):
        print(f"  {EPISODE}: built")
        return
    print(f"  {EPISODE}: building from data/history ...")
    subprocess.run([sys.executable, str(Path(__file__).with_name("build_replay.py")), EPISODE], check=True)


def reset_api(api: str) -> None:
    try:
        r = httpx.post(f"{api}/api/dev/demo-reset", timeout=60)   # stops the replay; integrated: resets Part B too
        if r.status_code == 404:
            httpx.post(f"{api}/api/replay/stop", timeout=30)        # older server without the dev route
        else:
            print(f"  {api}: reset {r.json()}")
        r = httpx.post(f"{api}/api/replay/start", json={"episode_id": EPISODE}, timeout=180)
        print(f"  {api}: {r.status_code} {r.json()}")
    except httpx.HTTPError:
        persist.submit("replay_state", [{"active": False, "episode_id": None, "clock": None, "step_h": None}])
        print(f"  API not reachable at {api}: start it, then POST /api/replay/start {{\"episode_id\": \"{EPISODE}\"}}")


def main() -> None:
    args = sys.argv[1:]
    api = args[args.index("--api") + 1] if "--api" in args else "http://127.0.0.1:8000"
    ingest_http.set_transport(None)
    if "--no-warm" not in args:
        print("1. warming snapshots")
        warm()
    print("2. replay data")
    ensure_replay()
    print("3. replay state")
    reset_api(api)


if __name__ == "__main__":
    main()
