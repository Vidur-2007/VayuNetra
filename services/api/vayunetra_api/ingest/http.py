"""Shared HTTP client for providers. Tests inject a transport with set_transport()."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import httpx

from ..core import clock

log = logging.getLogger("vayunetra.ingest")
logging.getLogger("httpx").setLevel(logging.WARNING)  # its INFO lines carry full URLs; the FIRMS key is in the path
UA ={"User-Agent": "vayunetra/0.1 (air-quality research demo)"}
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


class ProviderError(Exception):
    pass


def fetch(provider: str, key: str, url: str, *, params: dict | None = None, headers: dict | None = None,
          as_text: bool = False, timeout: float = 30.0) -> Fetched:
    """GET a provider resource. Raises ProviderError on any failure. Never logs URLs or params (keys)."""
    try:
        with client(timeout) as c:
            r = c.get(url, params=params, headers=headers)
        if r.status_code != 200:
            raise ProviderError(f"{provider}/{key}: HTTP {r.status_code}")
        payload = {"text": r.text} if as_text else r.json()
    except (httpx.HTTPError, ValueError) as e:
        raise ProviderError(f"{provider}/{key}: {type(e).__name__}") from e
    return Fetched(payload, clock.now())
