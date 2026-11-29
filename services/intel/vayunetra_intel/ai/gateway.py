"""LLM gateway (master §6.2): one entry point for every LLM task in Part B.

- Task registry → primary + fallback provider: Gemini free tier (reasoning, vision), Groq free tier (fast, text).
- 12 s timeout, one jittered retry on 429/5xx/timeout/network, then the next provider.
- JSON responses validated with a Pydantic model; one repair attempt, else next provider.
- 24 h response cache in `ai_cache`, keyed by sha256(task + model chain + inputs). DEMO_MODE replays any hit
  (no expiry) so the demo never depends on a live LLM.
- Call log in `ai_calls`: task, provider, model, latency, ok, fallback_used, cached, error code — never prompts or keys.
- FORCE_FAIL_GEMINI / FORCE_FAIL_GROQ simulate outages. No key configured == provider unavailable.
- Every prompt is PII-masked here as a last line of defence (callers should already pass masked text).

`run()` returns (dict | None, meta); None means "use your deterministic fallback".
`generate()` renders the task's prompt file and always returns a dict, falling back to `fallbacks.FALLBACKS[task]`.
"""
from __future__ import annotations

import hashlib
import json
import logging
import random
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import httpx
from pydantic import BaseModel, ValidationError
from sqlalchemy import delete, insert, select

from ..config import get_settings
from ..db import ai_cache, ai_calls, session_scope
from . import prompts
from .pii import mask_pii
from .providers import gemini as _gemini
from .providers import groq as _groq
from .providers.errors import ProviderError

log = logging.getLogger("vayunetra.intel.ai")

# task -> ordered (provider, tier) chain
TASKS: dict[str, list[tuple[str, str]]] = {
    "supervisor_plan": [("groq", "main"), ("gemini", "lite")],
    "explain_hypothesis": [("gemini", "main"), ("groq", "main")],
    "verifier_wording": [("groq", "small"), ("gemini", "lite")],
    "translate_alert": [("gemini", "main"), ("groq", "main")],
    "report_plan": [("gemini", "main"), ("groq", "main")],
    "daily_brief": [("groq", "main"), ("gemini", "lite")],
    "assistant_tools": [("groq", "main"), ("gemini", "lite")],
    "assistant_answer": [("gemini", "main"), ("groq", "main")],
    "vision_label": [("gemini", "main")],
}
NO_CACHE: set[str] = set()     # every task is cached by default (24 h; forever in DEMO_MODE)


def _call_gemini(model: str, prompt: str, images, timeout: float) -> str:
    return _gemini.call(model, prompt, images, timeout)


def _call_groq(model: str, prompt: str, timeout: float) -> str:
    return _groq.call(model, prompt, timeout)


def _model_name(provider: str, tier: str) -> str:
    s = get_settings()
    if provider == "gemini":
        return s.gemini_model_main if tier == "main" else s.gemini_model_lite
    return s.groq_model_main if tier == "main" else s.groq_model_small


def provider_available(provider: str) -> bool:
    s = get_settings()
    if provider == "gemini":
        return bool(s.gemini_api_key) and not s.force_fail_gemini
    return bool(s.groq_api_key) and not s.force_fail_groq


def status() -> dict:
    return {p: "configured" if provider_available(p) else "unavailable" for p in ("gemini", "groq")} | {
        "demo_mode": get_settings().demo_mode}


def _parse_json(text: str) -> dict:
    text = (text or "").strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no json object")
    return json.loads(m.group(0))


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------- call log (never prompts or keys)
def _log_call(task: str, provider: str, model: str | None, ms: float, ok: bool, fallback: bool,
              code: str | None, cached: bool = False) -> None:
    from .. import tracing
    tracing.generation(task, provider, model, ms, ok, fallback, cached, trace_id=tracing_trace_id(), error=code)
    try:
        with session_scope() as db:
            db.execute(insert(ai_calls).values(task=task, provider=provider, model=model, latency_ms=int(ms), ok=ok,
                                               fallback_used=fallback, cached=cached, error_code=code,
                                               created_at=_now()))
    except Exception:
        log.warning("could not log ai call task=%s", task)


def tracing_trace_id() -> str | None:
    from ..agents.runs import current_trace
    return current_trace.get()


# ---------- cache
def _cache_get(key: str) -> dict | None:
    try:
        with session_scope() as db:
            row = db.execute(select(ai_cache.c.response, ai_cache.c.provider, ai_cache.c.expires_at)
                             .where(ai_cache.c.key == key)).first()
    except Exception:
        return None
    if row is None:
        return None
    expires = row.expires_at
    if expires is not None and not get_settings().demo_mode:
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires < _now():
            return None
    return {"response": row.response, "provider": row.provider}


def _cache_put(key: str, task: str, provider: str, data: dict) -> None:
    s = get_settings()
    now = _now()
    expires = None if s.demo_mode else now + timedelta(hours=s.ai_cache_ttl_h)
    try:
        with session_scope() as db:
            db.execute(delete(ai_cache).where(ai_cache.c.key == key))
            db.execute(insert(ai_cache).values(key=key, task=task, provider=provider, response=data,
                                               created_at=now, expires_at=expires))
    except Exception:
        log.warning("could not write ai cache task=%s", task)


def cache_key(task: str, prompt: str, images=None, extra: str = "") -> str:
    chain = ",".join(f"{p}:{_model_name(p, t)}" for p, t in TASKS[task])
    img = "".join(hashlib.sha256(b).hexdigest()[:16] for b, _ in (images or []))
    return hashlib.sha256(f"{task}|{chain}|{prompt}|{img}|{extra}".encode()).hexdigest()


# ---------- core
def run(task: str, prompt: str, schema: type[BaseModel] | None = None,
        images: list[tuple[bytes, str]] | None = None, cache: bool | None = None,
        cache_extra: str = "") -> tuple[dict | None, dict]:
    if task not in TASKS:
        raise KeyError(f"unknown ai task {task!r}")
    s = get_settings()
    prompt = mask_pii(prompt)
    use_cache = (task not in NO_CACHE) if cache is None else cache
    key = cache_key(task, prompt, images, cache_extra)
    meta: dict[str, Any] = {"task": task, "provider": "none", "model": None, "latency_ms": 0, "cached": False,
                            "fallback_used": False, "error": None, "cache_key": key}

    if use_cache or s.demo_mode:
        hit = _cache_get(key)
        if hit is not None:
            data = hit["response"]
            if schema is None or _valid(schema, data):
                meta.update(provider=hit["provider"], cached=True)
                _log_call(task, hit["provider"], None, 0, True, False, None, cached=True)
                return data, meta

    for idx, (provider, tier) in enumerate(TASKS[task]):
        if not provider_available(provider):
            meta["error"] = meta["error"] or f"{provider}_unavailable"
            continue
        if provider == "groq" and images:
            continue                              # Groq path is text-only
        model = _model_name(provider, tier)
        timeout = max(s.ai_timeout_s, 20.0) if images else s.ai_timeout_s
        for attempt in range(2):
            t0 = time.perf_counter()
            try:
                raw = _invoke(provider, model, prompt, images, timeout)
                try:
                    data = _validate(schema, _parse_json(raw))
                except (ValueError, ValidationError) as ve:       # one repair attempt
                    raw = _invoke(provider, model, _repair_prompt(schema, ve, raw), None, timeout)
                    data = _validate(schema, _parse_json(raw))
                ms = (time.perf_counter() - t0) * 1000
                _log_call(task, provider, model, ms, True, idx > 0, None)
                meta.update(provider=provider, model=model, latency_ms=int(ms), fallback_used=idx > 0, error=None)
                if use_cache or s.demo_mode:
                    _cache_put(key, task, provider, data)
                return data, meta
            except (ProviderError, httpx.TimeoutException, httpx.TransportError, ValueError, ValidationError) as e:
                ms = (time.perf_counter() - t0) * 1000
                if isinstance(e, ProviderError):
                    code, retryable = e.code, e.retryable
                elif isinstance(e, httpx.TimeoutException):
                    code, retryable = "timeout", True
                elif isinstance(e, httpx.TransportError):
                    code, retryable = "network", True
                else:
                    code, retryable = "malformed", False
                _log_call(task, provider, model, ms, False, idx > 0, code)
                meta["error"] = code
                log.warning("ai task=%s provider=%s failed code=%s attempt=%d", task, provider, code, attempt)
                if retryable and attempt == 0:
                    time.sleep(0.8 + random.random() * 0.4)       # one jittered retry
                    continue
                break

    meta["fallback_used"] = True
    meta["provider"] = "fallback"
    _log_call(task, "fallback", "deterministic", 0, True, True, meta["error"])
    return None, meta


def invalidate(key: str | None) -> None:
    """Drop a cached response (e.g. LLM text the verifier rejected), so it is not replayed."""
    if not key:
        return
    try:
        with session_scope() as db:
            db.execute(delete(ai_cache).where(ai_cache.c.key == key))
    except Exception:
        log.warning("could not invalidate ai cache entry")


def generate(task: str, variables: dict[str, Any], schema: type[BaseModel] | None = None,
             fallback: Callable[[dict[str, Any]], dict] | None = None,
             images: list[tuple[bytes, str]] | None = None) -> tuple[dict, dict]:
    """Render `ai/prompts/<task>.md`, run it, and fall back deterministically. Always returns a dict."""
    from .fallbacks import FALLBACKS

    data, meta = run(task, prompts.render(task, **variables), schema, images)
    if data is not None:
        return data, meta
    fb = fallback or FALLBACKS[task]
    out = fb(variables)
    if schema is not None:
        out = schema.model_validate(out).model_dump()
    meta["deterministic"] = True
    return out, meta


def _invoke(provider: str, model: str, prompt: str, images, timeout: float) -> str:
    if provider == "gemini":
        return _call_gemini(model, prompt, images, timeout)
    return _call_groq(model, prompt, timeout)


def _validate(schema: type[BaseModel] | None, data: dict) -> dict:
    return schema.model_validate(data).model_dump() if schema else data


def _valid(schema: type[BaseModel], data: Any) -> bool:
    try:
        schema.model_validate(data)
        return True
    except ValidationError:
        return False


def _repair_prompt(schema: type[BaseModel] | None, err: Exception, raw: str) -> str:
    shape = json.dumps(schema.model_json_schema()) if schema else "a single JSON object"
    return (f"Fix this JSON so it matches the schema {shape}. Error: {str(err)[:300]}. "
            f"JSON: {(raw or '')[:3000]}. Respond with JSON only.")
