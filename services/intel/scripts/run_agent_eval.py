"""Run the 20 scripted agent-evaluation scenarios (B18) and save data/agent_eval/results.json.

    python services/intel/scripts/run_agent_eval.py

Runs the real LangGraph investigation and assistant on synthetic scenario ports (inline, no pacing). LLM
providers are used if keys are configured, otherwise deterministic fallbacks. Also records the metrics in
intel_metrics.
"""
import os
import sys
from datetime import datetime
from pathlib import Path

os.environ.setdefault("RUN_INLINE", "true")
os.environ.setdefault("AGENT_STEP_DELAY_S", "0")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import insert  # noqa: E402

from vayunetra_intel import evaluation  # noqa: E402
from vayunetra_intel.db import intel_metrics, session_scope  # noqa: E402


def main() -> None:
    res = evaluation.run()
    evaluation.save(res)
    for k, v in res["metrics"].items():
        print(f"{k:36s} {v}")
    for r in res["scenarios"]:
        print(f"  {r['id']:5s} truth={r['truth']:<18s} ranked={r['ranked']} status={r['status']} tools_ok={r['tools_ok']}"
              f" loops={r['verifier_loops']} missing={r['missing_tools']}")
    with session_scope() as db:
        for m in evaluation.metrics():
            db.execute(insert(intel_metrics).values(model=m["model"], version=m["version"], metric=m["metric"],
                                                    value=m["value"], split=m["split"],
                                                    computed_at=datetime.fromisoformat(m["computed_at"].replace("Z", "+00:00"))))


if __name__ == "__main__":
    main()
