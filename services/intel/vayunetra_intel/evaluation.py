"""Agent evaluation (B18): 20 scripted scenarios → tool selection, evidence citation, unnecessary calls, latency.

Each scenario (data/agent_eval/scenarios.json) describes a synthetic world — pollutant rises, PM ratio, hour, wind,
fires, land use, citizen reports, sensor fault — that `ScenarioPorts` turns into port responses. The full LangGraph
investigation runs on it (LLMs off unless keys are set), plus one assistant question per scenario.

Metrics (model "agents", split "scripted_eval", all SYNTHETIC):
- tool_selection_accuracy      runs that called every required tool and, for sensor faults, no attribution tool
- assistant_tool_selection_accuracy  assistant questions whose tools ⊇ the expected tools
- evidence_citation_accuracy   hypotheses whose evidence ids all exist, span ≥ 2 kinds, and whose text cites ≥ 1 of them
- unnecessary_calls_per_run    tool calls beyond one call per required tool (verifier loops count)
- p50_latency_s / p95_latency_s
- leading_top1_accuracy / leading_top3_accuracy  vs the scenario's true source; dismissal_accuracy for faults
"""
from __future__ import annotations

import json
import math
import re
import statistics
import time
from datetime import datetime, timedelta, timezone

from .config import DATA_DIR
from .engines.geo import move
from .engines.mitigation import band, pm25_subindex
from .schemas import (Episode, FeatureCollection, Fire, Forecast, ForecastPoint, Naqi, Reading, Weather)

EVAL_DIR = DATA_DIR / "agent_eval"
SCENARIOS = EVAL_DIR / "scenarios.json"
RESULTS = EVAL_DIR / "results.json"
REQUIRED = {"get_readings", "get_weather", "get_wind", "get_fires", "get_station_health", "back_trajectory",
            "nearby_features", "traffic_load", "citizen_reports_near", "forecast", "episode_risk", "optimise"}
EXPECTED_CALLS = {"get_readings": 2, "optimise": 2}        # local + regional readings; two budgets
FAULT_REQUIRED = {"get_readings", "get_weather", "get_wind", "get_fires", "get_station_health"}
ATTRIBUTION_TOOLS = {"nearby_features", "traffic_load", "citizen_reports_near", "back_trajectory", "optimise"}
BASE = {"pm25": 55.0, "pm10": 100.0, "no2": 30.0, "co": 0.8, "so2": 8.0, "o3": 40.0}
UNIT = {"co": "mg/m3"}


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


class ScenarioPorts:
    """Synthetic port responses for one scenario (origin 'simulated', provider 'eval:<id>')."""
    mode = "stub"

    def __init__(self, sc: dict):
        self.sc = sc
        self.clock = datetime.fromisoformat(sc["clock"].replace("Z", "+00:00"))
        self.lat, self.lng = sc["lat"], sc["lng"]
        self.stations = [("ev-ref", 0.8, 45, False), ("ev-lc1", 1.2, 200, True), ("ev-lc2", 1.6, 300, True),
                         ("rg-1", 9.0, 90, False), ("rg-2", 11.0, 250, False)]

    def _prov(self, at: datetime, sim: bool) -> dict:
        return {"origin": "simulated", "provider": f"eval:{self.sc['id']}", "is_simulated": True,
                "observed_at": _iso(at), "generated_at": _iso(at), "resolution": "station", "averaging_period": "1h"}

    def _value(self, p: str, k: int, station: str) -> float:
        sc = self.sc
        regional = station.startswith("rg")
        if regional and not sc.get("regional_rise"):
            mult = 1.0
        else:
            ramp = max(0.0, min(1.0, (k + 4) / 4))          # rises over the last 4 hours
            m = sc["rise"].get(p, 1.0)
            if p == "pm10":
                peak25 = BASE["pm25"] * sc["rise"].get("pm25", 1.0)
                m = (peak25 / sc["ratio"]) / BASE["pm10"]
            mult = 1 + (m - 1) * ramp * (0.9 if regional else 1.0)
        if sc.get("fault") and station == "ev-lc1":
            return round(BASE[p] * 1.0, 2)                   # flatlined sensor
        if sc.get("fault") and station != "ev-lc1":
            mult = 1.0                                        # nothing real happened
        wobble = 1 + 0.03 * math.sin(k * 1.7 + len(station))
        return round(BASE[p] * mult * wobble, 2)

    def readings_near(self, lat, lng, radius_km, hours):
        out = []
        for sid, d, b, sim in self.stations:
            if d > radius_km:
                continue
            for k in range(-min(hours, 24) + 1, 1):
                at = self.clock + timedelta(hours=k)
                for p in BASE:
                    out.append(Reading.model_validate({"station_id": sid, "pollutant": p, "value": self._value(p, k, sid),
                                                       "unit": UNIT.get(p, "ug/m3"), "provenance": self._prov(at, sim)}))
        return out

    def series(self, station_id, pollutant, hours):
        return [r for r in self.readings_near(self.lat, self.lng, 99, hours) if r.station_id == station_id
                and r.pollutant == pollutant]

    def _weather(self, at: datetime) -> Weather:
        w = self.sc["wind"]
        return Weather.model_validate({"temp_c": 26.0, "rh": w.get("rh", 60.0), "wind_speed_ms": w["speed"],
                                       "wind_dir_deg": w["dir"], "blh_m": w.get("blh", 600.0),
                                       "provenance": {**self._prov(at, False), "resolution": "grid-11km"}})

    def weather_at(self, lat, lng, at):
        return self._weather(self.clock)

    def wind_history(self, lat, lng, hours):
        return [self._weather(self.clock + timedelta(hours=k)) for k in range(-hours + 1, 1)]

    def fires_near(self, lat, lng, radius_km, hours):
        out = []
        for i, f in enumerate(self.sc.get("fires", [])):
            if f["dist_km"] <= radius_km:
                la, ln = move(self.lat, self.lng, f["bearing"], f["dist_km"])
                out.append(Fire.model_validate({"id": f"f{i}", "lat": la, "lng": ln, "frp": 12.0, "confidence": "high",
                                                "detected_at": _iso(self.clock - timedelta(hours=3)),
                                                "provenance": {**self._prov(self.clock, False), "resolution": "grid-1km"}}))
        return out

    def features_near(self, lat, lng, radius_km, kinds):
        feats = []
        for f in self.sc.get("features", []):
            if f["kind"] in kinds and f["dist_km"] <= radius_km:
                la, ln = move(self.lat, self.lng, f["bearing"], f["dist_km"])
                feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [ln, la]},
                              "properties": {"kind": f["kind"], "source": "eval"}})
        return FeatureCollection.model_validate({"type": "FeatureCollection", "features": feats})

    def naqi_now(self, ward_id):
        v = pm25_subindex(BASE["pm25"] * self.sc["rise"].get("pm25", 1.0))
        return Naqi.model_validate({"value": v, "band": band(v), "dominant": "pm25", "sufficient": True,
                                    "sub_indices": {"pm25": v}, "provenance": {**self._prov(self.clock, False),
                                                                               "resolution": "ward"}})

    def forecast(self, kind, id, pollutant):
        peak = BASE["pm25"] * self.sc["rise"].get("pm25", 1.0)
        pts = [{"valid_at": _iso(self.clock + timedelta(hours=h)), "horizon_h": h, "p10": round(peak * 0.7, 1),
                "p50": round(peak * 0.85, 1), "p90": round(peak * 1.05, 1)} for h in range(1, 25)]
        return Forecast.model_validate({"target": {"kind": kind, "id": id}, "pollutant": pollutant,
                                        "issued_at": _iso(self.clock), "model_version": "eval", "points": pts,
                                        "provenance": {**self._prov(self.clock, False), "origin": "forecast",
                                                       "resolution": "ward"}})

    def episode(self, ward_id):
        return Episode.model_validate({"ward_id": ward_id, "threshold": 200, "probability": 0.5,
                                       "provenance": {**self._prov(self.clock, False), "origin": "forecast",
                                                      "resolution": "ward"}})

    def hotspots(self):
        return []

    def ward_series(self, ward_id, pollutant, hours):
        return []

    def weather_normalised(self, ward_id, pollutant, hours):
        return []

    def replay_clock(self):
        return self.clock

    def ward_ids(self, lat=None, lng=None):
        return []


def load_scenarios() -> list[dict]:
    return json.loads(SCENARIOS.read_text(encoding="utf-8"))["scenarios"]


def run(scenarios: list[dict] | None = None) -> dict:
    """Run every scenario through the graph and the assistant; returns the results dict (also written to disk)."""
    from . import ports
    from .agents.assistant import answer
    from .intake import on_pollution_event, reset_seen
    from .store import store
    scenarios = scenarios or load_scenarios()
    rows = []
    try:
        for sc in scenarios:
            store.reset()
            reset_seen()
            ports.set_ports(ScenarioPorts(sc))
            for i, r in enumerate(sc.get("reports", [])):
                la, ln = move(sc["lat"], sc["lng"], 90 * i, 0.4 + 0.3 * i)
                store.reports[f"rpt_eval_{i}"] = {"id": f"rpt_eval_{i}", "kind": r, "lat": la, "lng": ln, "lang": "en",
                                                  "created_at": sc["clock"], "status": "received"}
            ev = {"id": f"evt_{sc['id']}", "ward_id": sc["ward_id"], "lat": sc["lat"], "lng": sc["lng"],
                  "pollutant": sc.get("pollutant", "pm25"), "value": round(BASE["pm25"] * sc["rise"].get("pm25", 1.0), 1),
                  "baseline": BASE["pm25"], "z": 5.0, "detected_at": sc["clock"],
                  "station_ids": ["ev-lc1"] if sc.get("fault") else ["ev-ref", "ev-lc1"],
                  "severity": "severe", "is_replay": False}
            t0 = time.perf_counter()
            inc = on_pollution_event(ev)
            latency = time.perf_counter() - t0
            inv = store.investigations[store.incidents[inc.id]["investigation_id"]]
            q_t0 = time.perf_counter()
            asst = answer(sc["question"], "en", sc["ward_id"], store)
            rows.append(_score(sc, store.incidents[inc.id], inv, asst, latency, time.perf_counter() - q_t0))
    finally:
        ports.set_ports(None)
        store.reset()
    return summarise(rows)


def _score(sc: dict, inc: dict, inv: dict, asst: dict, latency: float, q_latency: float) -> dict:
    calls = [s["tool"] for s in inv["steps"] if s["kind"] == "tool_called"]
    called = set(calls)
    fault = bool(sc.get("fault"))
    required = FAULT_REQUIRED if fault else REQUIRED
    tools_ok = required <= called and (not fault or not (called & ATTRIBUTION_TOOLS))
    ev = {e["id"]: e for e in inv.get("evidence") or []}
    cite_ok, cite_n = 0, 0
    for h in inv.get("hypotheses") or []:
        cite_n += 1
        ids_ok = h["evidence_for"] and all(i in ev for i in h["evidence_for"] + h["evidence_against"])
        kinds = {ev[i]["kind"] for i in h["evidence_for"] if i in ev}
        cited_in_text = set(re.findall(r"\[(ev_[\w]+)\]", h.get("explanation") or "")) & set(ev)
        cite_ok += int(bool(ids_ok) and len(kinds) >= 2 and bool(cited_in_text))
    ranked = [h["source"] for h in inv.get("hypotheses") or []]
    return {"id": sc["id"], "truth": sc["truth"], "fault": fault, "status": inc["status"], "ranked": ranked,
            "top1": (ranked[:1] == [sc["truth"]]) if not fault else None,
            "top3": (sc["truth"] in ranked[:3]) if not fault else None,
            "dismissed": inc["status"] == "dismissed", "tools_ok": tools_ok,
            "unnecessary_calls": sum(max(0, calls.count(t) - (EXPECTED_CALLS.get(t, 1) if t in required else 0))
                                     for t in called),
            "missing_tools": sorted(required - called), "citations_ok": cite_ok, "citations_n": cite_n,
            "assistant_tools": asst["tools_used"],
            "assistant_ok": set(sc["expected_assistant_tools"]) <= set(asst["tools_used"]),
            "latency_s": round(latency, 3), "assistant_latency_s": round(q_latency, 3),
            "verifier_loops": sum(1 for s in inv["steps"] if s["kind"] == "verifier_decision"
                                  and (s.get("output") or {}).get("action") == "loop")}


def summarise(rows: list[dict]) -> dict:
    attr = [r for r in rows if not r["fault"]]
    faults = [r for r in rows if r["fault"]]
    lat = sorted(r["latency_s"] for r in rows)
    cn = sum(r["citations_n"] for r in rows)
    metrics = {
        "tool_selection_accuracy": sum(r["tools_ok"] for r in rows) / len(rows),
        "assistant_tool_selection_accuracy": sum(r["assistant_ok"] for r in rows) / len(rows),
        "evidence_citation_accuracy": (sum(r["citations_ok"] for r in rows) / cn) if cn else 0.0,
        "unnecessary_calls_per_run": sum(r["unnecessary_calls"] for r in rows) / len(rows),
        "p50_latency_s": statistics.median(lat),
        "p95_latency_s": lat[min(len(lat) - 1, math.ceil(0.95 * len(lat)) - 1)],
        "leading_top1_accuracy": sum(bool(r["top1"]) for r in attr) / len(attr) if attr else 0.0,
        "leading_top3_accuracy": sum(bool(r["top3"]) for r in attr) / len(attr) if attr else 0.0,
        "dismissal_accuracy": sum(r["dismissed"] for r in faults) / len(faults) if faults else 0.0,
    }
    out = {"model": "agents", "version": "v1", "split": "scripted_eval", "n_scenarios": len(rows),
           "computed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "metrics": {k: round(v, 4) for k, v in metrics.items()}, "scenarios": rows,
           "note": "20 scripted synthetic scenarios (data/agent_eval/scenarios.json), written by the Part B team "
                   "alongside the evidence rules: they show the agents call the right tools, cite evidence and follow "
                   "their rules end to end. They are not an independent or field validation of attribution accuracy. "
                   "LLM providers as configured when run."}
    return out


def save(results: dict) -> None:
    RESULTS.write_text(json.dumps(results, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def metrics() -> list[dict]:
    """ModelMetric rows for /api/intel/metrics from the last saved evaluation."""
    if not RESULTS.exists():
        return []
    r = json.loads(RESULTS.read_text(encoding="utf-8"))
    return [{"model": "agents", "version": r["version"], "metric": k, "value": v, "split": r["split"],
             "computed_at": r["computed_at"]} for k, v in r["metrics"].items()]
