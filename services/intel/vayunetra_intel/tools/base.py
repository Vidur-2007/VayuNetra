"""Tool plumbing: typed outputs (data + Evidence[]), a registry the agents and the assistant share, provenance helpers.

Tools are deterministic and reach Part A only through `ports`. Evidence they emit is *descriptive* (what was
observed, with provenance); which source categories it supports or contradicts is decided by the evidence
engine (engines/evidence.py), except where a tool's observation is direct (e.g. a citizen report of burning).
"""
from __future__ import annotations

import inspect
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from ..config import get_settings
from ..schemas import Evidence, Provenance


@dataclass
class ToolOutput:
    data: dict[str, Any]
    evidence: list[Evidence] = field(default_factory=list)
    ms: float = 0.0

    def summary(self) -> dict:
        """Compact output for an AgentStep (evidence ids, not the full objects)."""
        out = {k: v for k, v in self.data.items()
               if not k.startswith("_") and (not isinstance(v, list) or len(v) <= 8)}
        if self.evidence:
            out["evidence"] = [e.id for e in self.evidence]
        return out


@dataclass
class ToolSpec:
    name: str
    description: str
    fn: Callable[..., ToolOutput]
    params: list[str]


TOOLS: dict[str, ToolSpec] = {}


def tool(name: str, description: str):
    def deco(fn):
        params = [p for p in inspect.signature(fn).parameters]
        TOOLS[name] = ToolSpec(name, description, fn, params)
        return fn
    return deco


def call(name: str, **kwargs) -> ToolOutput:
    spec = TOOLS[name]
    t0 = time.perf_counter()
    out = spec.fn(**{k: v for k, v in kwargs.items() if k in spec.params})
    out.ms = round((time.perf_counter() - t0) * 1000, 1)
    return out


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def data_origin(provs: list[Provenance], provider: str, resolution: str = "station") -> dict:
    """Provenance for evidence derived from source records: inherits origin/provider/simulated flags from the inputs.
    With no records (e.g. 'no fires found'), the origin reflects the ports mode: stub fixtures are replay data."""
    if provs:
        origins = {p.origin for p in provs}
        origin = "replay" if "replay" in origins else "simulated" if origins == {"simulated"} else \
            next(iter(origins)) if len(origins) == 1 else "observed"
        providers = sorted({p.provider for p in provs})
        lineage = sorted({x for p in provs for x in (p.lineage or [])} | set(providers))[:8]
        return {"origin": origin, "provider": providers[0] if len(providers) == 1 else provider,
                "is_simulated": any(p.is_simulated for p in provs), "generated_at": now_iso(),
                "resolution": resolution, "lineage": lineage,
                "observed_at": max((p.observed_at for p in provs if p.observed_at), default=None)}
    stub = get_settings().ports_mode == "stub"
    return {"origin": "replay" if stub else "observed", "provider": f"fixture:{provider}" if stub else provider,
            "is_simulated": False, "generated_at": now_iso(), "resolution": resolution,
            "lineage": ["intel-stub-fixture"] if stub else [provider]}


def evidence(id: str, kind: str, summary: str, prov: dict, value: float | None = None, unit: str | None = None,
             supports: list[str] | None = None, contradicts: list[str] | None = None,
             lat: float | None = None, lng: float | None = None, strength: str | None = None) -> Evidence:
    p = {k: v for k, v in prov.items() if v is not None}
    if strength:
        p["uncertainty"] = {"kind": "strength", "level": strength}
    return Evidence.model_validate({
        "id": id, "kind": kind, "summary": summary, "value": value, "unit": unit, "supports": supports or [],
        "contradicts": contradicts or [], "lat": lat, "lng": lng, "provenance": p})
