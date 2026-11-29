"""A18: anomaly and episode evaluation (ml/evaluate_detectors.py) stored and served as model metrics."""
import json

from vayunetra_api.core.config import MODELS_DIR
from vayunetra_api.engines import model_metrics

DOC = json.loads((MODELS_DIR / "evaluation.json").read_text(encoding="utf-8"))


def test_evaluation_covers_both_detectors():
    rows = {(m.model, m.metric) for m in model_metrics.all_metrics()}
    assert {("anomaly", "precision"), ("anomaly", "recall"), ("anomaly", "real_events_per_station_day")} <= rows
    assert {("episode", "precision"), ("episode", "recall"), ("episode", "brier")} <= rows


def test_values_are_rates_and_counts_add_up():
    a, e = DOC["anomaly"], DOC["episode"]
    assert 0 <= a["precision"] <= 1 and 0 <= a["recall"] <= 1
    assert a["tp"] + a["fn"] == a["windows"] and a["windows"] >= 20
    assert sum(a["fault_false_alarms"].values()) == a["fault_events"]
    assert e["tp"] + e["fn"] == round(e["base_rate"] * e["n"]) and 0 <= e["brier"] <= 1


def test_splits_describe_the_test_data():
    for m in model_metrics.all_metrics():
        if m.model in ("anomaly", "episode"):
            assert "fixture" not in m.split and ("2025" in m.split)
