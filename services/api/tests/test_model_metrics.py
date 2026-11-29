"""A13: forecast metrics vs persistence and CAMS per horizon, served by /api/trust/metrics."""
import json

from vayunetra_api.backends import FixtureBackend, LiveBackend, set_backend
from vayunetra_api.core.config import MODELS_DIR
from vayunetra_api.engines import model_metrics

DOC = json.loads((MODELS_DIR / "forecast" / "metrics.json").read_text(encoding="utf-8"))


def test_every_horizon_has_mae_rmse_bias_vs_both_baselines_and_coverage():
    rows = [m for m in model_metrics.all_metrics() if m.model.startswith("forecast_")]
    for pol in ("pm25", "pm10"):
        for h in DOC["horizons"]:
            got = {(m.metric, m.baseline.name if m.baseline else None) for m in rows if m.model == f"forecast_{pol}" and m.horizon_h == h}
            assert got == {(x, b) for x in ("mae", "rmse", "bias") for b in ("persistence", "cams")} | {("p10_p90_coverage", None)}


def test_split_is_chronological_and_says_so():
    assert all("chronological" in m.split and "lockdown" in m.split for m in model_metrics.all_metrics() if m.model.startswith("forecast_"))


def test_serve_decision_follows_cams_comparison():
    for pol, by_h in DOC["serve"].items():
        for h, choice in by_h.items():
            mae = {m.baseline.name: (m.value, m.baseline.value) for m in model_metrics.all_metrics()
                   if m.model == f"forecast_{pol}" and m.metric == "mae" and m.horizon_h == float(h)}
            model_mae, cams_mae = mae["cams"]
            assert choice == ("cams" if model_mae > cams_mae else "model")


def test_coverage_is_plausible():
    cov = [m.value for m in model_metrics.all_metrics() if m.metric == "p10_p90_coverage"]
    assert cov and all(0.6 <= c <= 0.95 for c in cov)


def test_endpoint_serves_real_metrics(client):
    set_backend(LiveBackend())
    try:
        rows = client.get("/api/trust/metrics").json()
        assert len(rows) >= 2 * len(DOC["horizons"]) * 7
        assert all("fixture" not in r["split"] for r in rows)
    finally:
        set_backend(FixtureBackend())


def test_db_rows_shape():
    r = model_metrics.db_rows()[0]
    assert set(r) == {"model", "version", "metric", "horizon_h", "value", "baseline_name", "baseline_value", "split", "computed_at"}
