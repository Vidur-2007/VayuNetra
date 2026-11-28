"""Shared HTTP fetch for providers, with A3 snapshot fallback.

Every successful response is saved as the provider's last good snapshot (runtime cache services/api/.cache/snapshots,
plus the `snapshots` table when a database is configured). When a fetch fails, the runtime snapshot is used, then
the committed golden snapshot in data/snapshots; the result is marked stale and every row parsed from it carries
`provenance.stale = true`. URLs and query params are never stored or logged (API keys live there).
Tests inject a transport with set_transport().
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

from ..core import clock
from ..core.config import SNAPSHOTS_DIR, get_settings

log = logging.getLogger("vayunetra.ingest")
logging.getLogger("httpx").setLevel(logging.WARNING)  # its INFO lines carry full URLs; the FIRMS key is in the path
UA = {"User-Agent": "vayunetra/0.1 (air-quality research demo)"}
_transport: httpx.BaseTransport | None = None


def set_transport(t: httpx.BaseTransport | None) -> None:
    global _transport
    _transport = t


def client(timeout: float = 30.0) -> httpx.Client:
    return httpx.Client(timeout=timeout, headers=UA, transport=_transport, follow_redirects=True)


@dataclass
class Fetched:
    payload: Any          # parsed JSON, or {"text": ...} for CSV
    fetched_at: datetime
    stale: bool = False
    source: str = "network"   # network | snapshot-cache | snapshot-golden


class ProviderError(Exception):
    pass


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name)


def snapshot_path(root: Path, provider: str, key: str) -> Path:
    return root / _safe(provider) / f"{_safe(key)}.json"


def cache_dir() -> Path:
    return Path(get_settings().snapshot_cache_dir)


def save_snapshot(provider: str, key: str, payload: Any, fetched_at: datetime) -> None:
    doc = {"provider": provider, "key": key, "fetched_at": clock.iso(fetched_at), "payload": payload}
    p = snapshot_path(cache_dir(), provider, key)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(doc, separators=(",", ":")), encoding="utf-8")
        tmp.replace(p)
    except OSError as e:
        log.warning("snapshot %s/%s not saved: %s", provider, key, type(e).__name__)
    from .. import persist  # local import: persist imports the store, which must not import this module back
    persist.submit("snapshots", [{"provider": provider, "key": key, "payload": json.dumps(payload),
                                  "fetched_at": clock.iso(fetched_at)}])


def load_snapshot(provider: str, key: str) -> Fetched | None:
    for root, label in ((cache_dir(), "snapshot-cache"), (SNAPSHOTS_DIR, "snapshot-golden")):
        p = snapshot_path(root, provider, key)
        if p.exists():
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
                return Fetched(doc["payload"], clock.parse(doc["fetched_at"]), stale=True, source=label)
            except (OSError, ValueError, KeyError):
                continue
    return None


def fetch(provider: str, key: str, url: str, *, params: dict | None = None, headers: dict | None = None,
          as_text: bool = False, timeout: float = 30.0, snapshot: bool = True) -> Fetched:
    """GET a provider resource; on failure fall back to its last good snapshot (stale). Raises ProviderError only
    when both the network and every snapshot fail."""
    try:
        with client(timeout) as c:
            r = c.get(url, params=params, headers=headers)
        if r.status_code != 200:
            raise ProviderError(f"{provider}/{key}: HTTP {r.status_code}")
        payload = {"text": r.text} if as_text else r.json()
    except (httpx.HTTPError, ValueError, ProviderError) as e:
        reason = str(e) if isinstance(e, ProviderError) else f"{provider}/{key}: {type(e).__name__}"
        snap = load_snapshot(provider, key) if snapshot else None
        if snap is None:
            raise ProviderError(reason) from e
        log.warning("%s; serving %s from %s", reason, snap.source, clock.iso(snap.fetched_at))
        return snap
    now = clock.now()
    if snapshot:
        save_snapshot(provider, key, payload, now)
    return Fetched(payload, now)
