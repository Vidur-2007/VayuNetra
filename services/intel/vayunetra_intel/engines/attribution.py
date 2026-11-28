"""Attribution (B3): XGBoost on synthetic labelled events + evidence scores → ranked Hypothesis[].

- Classifier: multi-class XGBoost over engines.evidence.FEATURES, trained on data/synthetic_events/events.csv,
  temperature-calibrated on a validation split. Top-1/top-3 accuracy on a held-out split → intel_metrics.
- Ranking: p = α · p_classifier + (1 − α) · p_evidence (α = 0.5), only over sources that cite evidence.
- Contribution is a RANGE (percent of the event's PM2.5), widened by weaker strength; never a point value.
- Strength: high / medium / low from blended probability, number of independent supporting evidence kinds and
  strong contradicting evidence. `missing` lists the evidence that would test each hypothesis.
- SHAP: XGBoost TreeSHAP (pred_contribs) top features for each ranked source.
"""
from __future__ import annotations

import csv
import json
import math
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..config import DATA_DIR, INTEL_DIR
from ..schemas import SOURCE_CATEGORIES
from .evidence import FEATURES, Fusion

MODEL_DIR = INTEL_DIR / "models"
MODEL_PATH = MODEL_DIR / "attribution_xgb.ubj"
META_PATH = MODEL_DIR / "attribution_meta.json"
EVENTS_PATH = DATA_DIR / "synthetic_events" / "events.csv"
CLASSES = list(SOURCE_CATEGORIES)
VERSION = "v1"
ALPHA = 0.5
MIN_P = 0.05
MAX_HYPOTHESES = 4
HALF_WIDTH = {"high": 10, "medium": 15, "low": 20}


# ---------- data
def load_events(path: Path = EVENTS_PATH) -> tuple[np.ndarray, np.ndarray]:
    X, y = [], []
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            X.append([float(row[f]) if row[f] != "" else np.nan for f in FEATURES])
            y.append(CLASSES.index(row["label"]))
    return np.array(X, dtype=float), np.array(y, dtype=int)


def _softmax(z: np.ndarray, t: float) -> np.ndarray:
    z = z / t
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def topk_accuracy(p: np.ndarray, y: np.ndarray, k: int) -> float:
    top = np.argsort(-p, axis=1)[:, :k]
    return float(np.mean([y[i] in top[i] for i in range(len(y))]))


# ---------- training
def train(X: np.ndarray, y: np.ndarray, seed: int = 7, rounds: int = 400) -> tuple[object, dict]:
    import xgboost as xgb

    rng = np.random.default_rng(seed)
    idx = rng.permutation(len(y))
    n_tr, n_va = int(0.7 * len(y)), int(0.15 * len(y))
    tr, va, te = idx[:n_tr], idx[n_tr:n_tr + n_va], idx[n_tr + n_va:]
    params = {"objective": "multi:softprob", "num_class": len(CLASSES), "max_depth": 4, "eta": 0.08,
              "subsample": 0.9, "colsample_bytree": 0.9, "min_child_weight": 2, "eval_metric": "mlogloss",
              "seed": seed, "nthread": 2}
    dtr = xgb.DMatrix(X[tr], label=y[tr], missing=np.nan, feature_names=FEATURES)
    dva = xgb.DMatrix(X[va], label=y[va], missing=np.nan, feature_names=FEATURES)
    dte = xgb.DMatrix(X[te], label=y[te], missing=np.nan, feature_names=FEATURES)
    booster = xgb.train(params, dtr, rounds, evals=[(dva, "val")], early_stopping_rounds=30, verbose_eval=False)
    it = (0, booster.best_iteration + 1)

    # temperature scaling on validation margins
    m_va = booster.predict(dva, output_margin=True, iteration_range=it)
    best_t, best_nll = 1.0, math.inf
    for t in np.arange(0.5, 3.01, 0.05):
        p = _softmax(m_va, t)
        nll = -float(np.mean(np.log(p[np.arange(len(va)), y[va]] + 1e-12)))
        if nll < best_nll:
            best_t, best_nll = float(round(t, 2)), nll
    p_te = _softmax(booster.predict(dte, output_margin=True, iteration_range=it), best_t)
    majority = np.bincount(y[tr], minlength=len(CLASSES)).argmax()
    meta = {
        "model": "attribution", "version": VERSION, "features": FEATURES, "classes": CLASSES,
        "temperature": best_t, "alpha": ALPHA, "best_iteration": int(booster.best_iteration),
        "n_train": int(len(tr)), "n_val": int(len(va)), "n_test": int(len(te)), "split": "synthetic_test",
        "trained_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "metrics": {
            "top1_accuracy": round(topk_accuracy(p_te, y[te], 1), 4),
            "top3_accuracy": round(topk_accuracy(p_te, y[te], 3), 4),
            "log_loss": round(-float(np.mean(np.log(p_te[np.arange(len(te)), y[te]] + 1e-12))), 4),
        },
        "baselines": {"top1_accuracy": {"name": "majority_class", "value": round(float(np.mean(y[te] == majority)), 4)},
                      "top3_accuracy": {"name": "top3_class_prior", "value": round(float(np.mean(
                          np.isin(y[te], np.argsort(-np.bincount(y[tr], minlength=len(CLASSES)))[:3]))), 4)}},
        "note": "Trained and evaluated on synthetic labelled events (data/synthetic_events); not field-validated.",
    }
    return booster, meta


def save(booster, meta: dict) -> None:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    booster.save_model(str(MODEL_PATH))
    META_PATH.write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    load_model.cache_clear()


@lru_cache
def load_model():
    import xgboost as xgb
    if not MODEL_PATH.exists():
        return None, None
    b = xgb.Booster()
    b.load_model(str(MODEL_PATH))
    return b, json.loads(META_PATH.read_text(encoding="utf-8"))


def metrics() -> list[dict]:
    """ModelMetric rows for /api/intel/metrics (labelled split='synthetic_test')."""
    _, meta = load_model()
    if not meta:
        return []
    out = []
    for name, value in meta["metrics"].items():
        row = {"model": "attribution", "version": meta["version"], "metric": name, "value": value,
               "split": meta["split"], "computed_at": meta["trained_at"]}
        if name in meta.get("baselines", {}):
            row["baseline"] = meta["baselines"][name]
        out.append(row)
    return out


# ---------- inference
def classify(features: dict[str, float]) -> tuple[dict[str, float], dict[str, list[dict]]]:
    """Calibrated class probabilities and per-class top SHAP contributions. Empty when no model is trained."""
    import xgboost as xgb
    booster, meta = load_model()
    if booster is None:
        return {}, {}
    x = np.array([[features.get(f, np.nan) if features.get(f) is not None else np.nan for f in FEATURES]], dtype=float)
    d = xgb.DMatrix(x, missing=np.nan, feature_names=FEATURES)
    it = (0, meta["best_iteration"] + 1)
    p = _softmax(booster.predict(d, output_margin=True, iteration_range=it), meta["temperature"])[0]
    contribs = booster.predict(d, pred_contribs=True, iteration_range=it)[0]     # (classes, features + bias)
    shap = {}
    for ci, c in enumerate(CLASSES):
        row = contribs[ci][:-1]
        top = np.argsort(-np.abs(row))[:5]
        shap[c] = [{"feature": FEATURES[j], "impact": round(float(row[j]), 3)} for j in top if abs(row[j]) > 1e-6]
    return {c: float(p[i]) for i, c in enumerate(CLASSES)}, shap


def _round5(x: float) -> float:
    return float(5 * round(x / 5))


def rank(fusion: Fusion, alpha: float = ALPHA) -> dict:
    """Blend classifier and evidence, keep sources that cite evidence, compute ranges and strength."""
    p_clf, shap = classify(fusion.features)
    p_ev = fusion.probs
    if p_clf:
        blend = {c: alpha * p_clf[c] + (1 - alpha) * p_ev[c] for c in CLASSES}
    else:
        blend = dict(p_ev)
    cited = [c for c in CLASSES if fusion.evidence_for[c]]
    if not cited:
        return {"hypotheses": [], "probs": blend, "classifier": p_clf, "shap": {}}
    tot = sum(blend[c] for c in cited)
    blend_c = {c: blend[c] / tot for c in cited}
    order = sorted(cited, key=lambda c: (-blend_c[c], c))
    kept = [c for c in order if blend_c[c] >= MIN_P][:MAX_HYPOTHESES] or order[:1]
    share_tot = sum(blend_c[c] for c in kept)
    strong_against = {e.id for e in fusion.evidence
                      if e.provenance.uncertainty and e.provenance.uncertainty.level == "high"}
    hyps = []
    for rank_i, c in enumerate(kept, start=1):
        p = blend_c[c]
        kinds = fusion.kinds_for[c]
        against = fusion.evidence_against[c]
        if p >= 0.45 and len(kinds) >= 2 and not (set(against) & strong_against):
            strength = "high"
        elif p >= 0.2 and (len(kinds) >= 2 or p >= 0.3):
            strength = "medium"
        else:
            strength = "low"
        mid = 100 * p / share_tot
        hw = HALF_WIDTH[strength]
        lo, hi = max(0.0, _round5(mid - hw)), min(100.0, _round5(mid + hw))
        if hi <= lo:
            hi = min(100.0, lo + 5)
        hyps.append({"source": c, "rank": rank_i, "contribution_low": lo, "contribution_high": hi,
                     "strength": strength, "evidence_for": list(fusion.evidence_for[c]),
                     "evidence_against": list(against), "missing": list(fusion.missing.get(c, []))})
    return {"hypotheses": hyps, "probs": {c: round(blend[c], 4) for c in CLASSES},
            "classifier": {c: round(v, 4) for c, v in p_clf.items()}, "shap": {c: shap.get(c, []) for c in kept}}
