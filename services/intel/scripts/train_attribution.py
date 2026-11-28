"""Regenerate the synthetic events and train the attribution classifier (B3).

    python services/intel/scripts/train_attribution.py

Writes data/synthetic_events/events.csv, services/intel/models/attribution_xgb.json + attribution_meta.json, and
records top-1/top-3 accuracy in intel_metrics (local SQLite by default, Postgres when DATABASE_URL is set).
"""
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parents[3] / "data" / "synthetic_events"))

import make_events  # noqa: E402
from sqlalchemy import insert  # noqa: E402

from vayunetra_intel.db import intel_metrics, session_scope  # noqa: E402
from vayunetra_intel.engines import attribution  # noqa: E402


def main() -> None:
    make_events.main()
    X, y = attribution.load_events()
    booster, meta = attribution.train(X, y)
    attribution.save(booster, meta)
    print("metrics:", meta["metrics"], "baselines:", meta["baselines"], "T =", meta["temperature"])
    with session_scope() as db:
        for row in attribution.metrics():
            db.execute(insert(intel_metrics).values(
                model=row["model"], version=row["version"], metric=row["metric"], value=row["value"],
                baseline_name=(row.get("baseline") or {}).get("name"), baseline_value=(row.get("baseline") or {}).get("value"),
                split=row["split"], computed_at=datetime.fromisoformat(row["computed_at"].replace("Z", "+00:00"))))
    print("recorded in intel_metrics")


if __name__ == "__main__":
    main()
