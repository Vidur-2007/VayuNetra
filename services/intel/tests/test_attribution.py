"""B3 attribution: trained model metrics, ranking rules (ranges, strength, evidence ids, missing), SHAP."""
import json

import numpy as np
import pytest

from vayunetra_intel import schemas as S
from vayunetra_intel.engines import attribution as A
from vayunetra_intel.engines.evidence import FEATURES

from .helpers import diwali_fusion


def test_trained_model_exists_and_beats_baselines():
    booster, meta = A.load_model()
    assert booster is not None and meta["features"] == FEATURES and meta["classes"] == A.CLASSES
    m, b = meta["metrics"], meta["baselines"]
    assert m["top1_accuracy"] >= 0.7 and m["top3_accuracy"] >= 0.88
    assert m["top1_accuracy"] > b["top1_accuracy"]["value"] + 0.4
    assert meta["split"] == "synthetic_test" and meta["n_train"] + meta["n_val"] + meta["n_test"] == 3000


def test_synthetic_events_file_has_3000_labelled_rows():
    X, y = A.load_events()
    assert X.shape == (3000, len(FEATURES)) and set(np.unique(y)) == set(range(len(A.CLASSES)))
    assert np.isnan(X).any()                     # missing data is part of the realism


def test_training_is_reproducible_on_a_small_sample():
    X, y = A.load_events()
    _, m1 = A.train(X[:900], y[:900], rounds=40)
    _, m2 = A.train(X[:900], y[:900], rounds=40)
    assert m1["metrics"] == m2["metrics"] and m1["metrics"]["top3_accuracy"] > 0.6


def test_rank_stub_diwali_event():
    fu = diwali_fusion(with_citizen=True)
    r = A.rank(fu)
    hyps = [S.Hypothesis.model_validate(h) for h in r["hypotheses"]]
    assert hyps[0].source == "other" and hyps[0].rank == 1
    assert [h.rank for h in hyps] == list(range(1, len(hyps) + 1)) and len(hyps) <= A.MAX_HYPOTHESES
    ids = {e.id for e in fu.evidence}
    for h in hyps:
        assert h.contribution_low < h.contribution_high and 0 <= h.contribution_low and h.contribution_high <= 100
        assert h.evidence_for and set(h.evidence_for) <= ids and set(h.evidence_against) <= ids
        assert h.missing and h.strength in ("low", "medium", "high")
    assert hyps[0].strength in ("medium", "high")
    assert r["shap"]["other"] and {"feature", "impact"} <= set(r["shap"]["other"][0])
    json.dumps(r)


def test_rank_is_deterministic():
    assert A.rank(diwali_fusion()) == A.rank(diwali_fusion())


def test_rank_without_model_falls_back_to_evidence(monkeypatch):
    monkeypatch.setattr(A, "classify", lambda f: ({}, {}))
    r = A.rank(diwali_fusion())
    assert r["hypotheses"][0]["source"] == "other" and r["classifier"] == {}


@pytest.mark.parametrize("p,kinds,expected", [(0.6, ["fire", "timing"], "high"), (0.6, ["fire"], "medium"),
                                              (0.25, ["fire", "timing"], "medium"), (0.1, ["fire"], "low")])
def test_strength_rules(p, kinds, expected):
    from vayunetra_intel.engines.evidence import Fusion
    cats = A.CLASSES
    probs = {c: (p if c == "traffic" else (1 - p) / (len(cats) - 1)) for c in cats}
    fu = Fusion(evidence=[], scores={c: 0 for c in cats}, probs=probs,
                evidence_for={c: ["ev_x"] for c in cats}, evidence_against={c: [] for c in cats},
                kinds_for={c: (kinds if c == "traffic" else ["fire"]) for c in cats}, missing={c: ["x"] for c in cats})
    import vayunetra_intel.engines.attribution as mod
    orig = mod.classify
    mod.classify = lambda f: ({}, {})
    try:
        h = next((x for x in A.rank(fu)["hypotheses"] if x["source"] == "traffic"), None)
    finally:
        mod.classify = orig
    if h is not None:
        assert h["strength"] == expected
    else:
        assert expected == "low"          # too weak to be kept among the top hypotheses


def test_metrics_endpoint_serves_trained_attribution_metrics(client):
    rows = client.get("/api/intel/metrics").json()
    top1 = next(r for r in rows if r["model"] == "attribution" and r["metric"] == "top1_accuracy")
    assert top1["value"] >= 0.7 and top1["split"] == "synthetic_test" and top1["baseline"]["name"] == "majority_class"
