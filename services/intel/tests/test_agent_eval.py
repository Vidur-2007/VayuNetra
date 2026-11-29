"""B18 agent evaluation: scenario file, synthetic ports, metric computation, /api/intel/metrics."""
import json

from vayunetra_intel import evaluation as E
from vayunetra_intel import schemas as S


def test_twenty_scenarios_cover_every_source_and_faults():
    scs = E.load_scenarios()
    assert len(scs) == 20 and len({s["id"] for s in scs}) == 20
    truths = {s["truth"] for s in scs}
    assert set(S.SOURCE_CATEGORIES) <= truths | {"sensor_fault"} and sum(bool(s.get("fault")) for s in scs) == 2
    for s in scs:
        assert s["question"] and s["expected_assistant_tools"] and s["wind"]["speed"] > 0


def test_scenario_ports_return_contract_models():
    sc = E.load_scenarios()[0]
    p = E.ScenarioPorts(sc)
    r = p.readings_near(sc["lat"], sc["lng"], 5, 24)
    assert r and all(isinstance(x, S.Reading) and x.provenance.is_simulated for x in r)
    assert isinstance(p.naqi_now("w"), S.Naqi) and isinstance(p.forecast("ward", "w", "pm25"), S.Forecast)
    assert p.features_near(sc["lat"], sc["lng"], 2, ["roads_major"]).features


def test_evaluation_runs_and_scores_a_sample(client):
    scs = {s["id"]: s for s in E.load_scenarios()}
    res = E.run([scs["trf1"], scs["ind1"], scs["flt1"]])
    m = res["metrics"]
    assert res["n_scenarios"] == 3 and res["split"] == "scripted_eval"
    assert m["tool_selection_accuracy"] == 1.0 and m["dismissal_accuracy"] == 1.0
    assert m["evidence_citation_accuracy"] == 1.0 and m["leading_top1_accuracy"] == 1.0
    assert m["unnecessary_calls_per_run"] == 0.0 and m["p50_latency_s"] > 0
    flt = next(r for r in res["scenarios"] if r["id"] == "flt1")
    assert flt["dismissed"] and not set(flt["missing_tools"])
    json.dumps(res)


def test_saved_results_feed_the_metrics_endpoint(client):
    saved = json.loads(E.RESULTS.read_text(encoding="utf-8"))
    assert saved["n_scenarios"] == 20 and "not an independent" in saved["note"]
    rows = client.get("/api/intel/metrics").json()
    agents = {r["metric"]: r for r in rows if r["model"] == "agents"}
    for k in ("tool_selection_accuracy", "evidence_citation_accuracy", "unnecessary_calls_per_run", "p50_latency_s"):
        assert agents[k]["split"] == "scripted_eval" and agents[k]["value"] == saved["metrics"][k]
    attribution = {r["metric"] for r in rows if r["model"] == "attribution"}
    assert {"top1_accuracy", "top3_accuracy"} <= attribution
    for r in rows:
        S.ModelMetric.model_validate(r)
