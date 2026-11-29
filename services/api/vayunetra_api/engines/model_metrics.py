"""A13 / A18: model evaluation rows (ModelMetric) produced by the training and evaluation scripts in ml/.

  ml/models/forecast/metrics.json   forecast MAE / RMSE / bias vs persistence and vs CAMS, p10-p90 coverage per horizon
  ml/models/evaluation.json         anomaly and episode precision / recall on replay + injected scenarios (A18)
Served by /api/trust/metrics and written to the `model_metrics` table at startup when a database is configured.
"""
from __future__ import annotations

import json
from functools import lru_cache

from pydantic import TypeAdapter

from .. import schemas as s
from ..core.config import MODELS_DIR

FILES = (MODELS_DIR / "forecast" / "metrics.json", MODELS_DIR / "evaluation.json")


@lru_cache(maxsize=1)
def all_metrics() -> tuple[s.ModelMetric, ...]:
    rows = []
    for path in FILES:
        if path.exists():
            rows += json.loads(path.read_text(encoding="utf-8"))["metrics"]
    return tuple(TypeAdapter(list[s.ModelMetric]).validate_python(rows))


def db_rows() -> list[dict]:
    return [{"model": m.model, "version": m.version, "metric": m.metric, "horizon_h": m.horizon_h, "value": m.value,
             "baseline_name": m.baseline.name if m.baseline else None,
             "baseline_value": m.baseline.value if m.baseline else None, "split": m.split, "computed_at": m.computed_at}
            for m in all_metrics()]
