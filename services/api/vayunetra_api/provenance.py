"""Build master §7.1 Provenance objects. Every value Part A stores or returns goes through here.

Rules enforced: origin 'simulated' and 'replay' rows from synthetic sources always carry is_simulated=True when the
caller says so; 'simulated' origin can never be is_simulated=False.
"""
from __future__ import annotations

from datetime import datetime

from . import schemas as s
from .core import clock


def make(origin: str, provider: str, resolution: str, *, observed_at: datetime | str | None = None,
         averaging_period: str | None = None, quality_score: float | None = None,
         uncertainty: s.Uncertainty | dict | None = None, lineage: list[str] | None = None,
         is_simulated: bool = False, stale: bool | None = None, generated_at: datetime | None = None) -> s.Provenance:
    if origin == "simulated":
        is_simulated = True
    if isinstance(observed_at, datetime):
        observed_at = clock.iso(observed_at)
    if isinstance(uncertainty, dict):
        uncertainty = s.Uncertainty(**uncertainty)
    if quality_score is not None:
        quality_score = round(min(1.0, max(0.0, quality_score)), 3)
    return s.Provenance(origin=origin, provider=provider, is_simulated=is_simulated, observed_at=observed_at,
                        generated_at=clock.iso(generated_at or clock.now()), resolution=resolution,
                        averaging_period=averaging_period, quality_score=quality_score, uncertainty=uncertainty,
                        lineage=lineage or None, stale=True if stale else None)


def as_replay(p: s.Provenance, episode_id: str, synthetic: bool) -> s.Provenance:
    """Re-label a provenance for replay: origin 'replay', provider 'replay:<id>', original provider kept in lineage."""
    lineage = [f"{p.origin}:{p.provider}"] + (p.lineage or [])
    return p.model_copy(update={"origin": "replay", "provider": f"replay:{episode_id}",
                                "is_simulated": p.is_simulated or synthetic, "lineage": lineage})
