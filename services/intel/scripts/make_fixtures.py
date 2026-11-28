"""Generate B's stub fixtures (services/intel/fixtures/{ports,api}/*.json) deterministically.

One coherent story, all labelled as replay/fixture data:
- inc_diwali_kkp   Diwali 2025 night spike in Kukatpally → investigation awaiting approval (2 portfolios).
- inc_bhogi_mkg    Bhogi 2026 morning bonfires in Malkajgiri → closed, with report and verification.
- inc_fault_snt    Flatlined low-cost sensor in Sanathnagar → dismissed by sensor_validation.

Fixture numbers are illustrative replay values, not engine output; every object says so in its provenance
(provider 'fixture:<episode>', lineage ['intel-stub-fixture']). Run:  python services/intel/scripts/make_fixtures.py
"""
from __future__ import annotations

import json
import math
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "fixtures"
UTC = timezone.utc
rng = random.Random(2025)

T_DIWALI = datetime(2025, 10, 20, 16, 30, tzinfo=UTC)     # 22:00 IST Diwali night
T_BHOGI = datetime(2026, 1, 14, 1, 30, tzinfo=UTC)        # 07:00 IST Bhogi morning
T_FAULT = datetime(2025, 10, 19, 6, 30, tzinfo=UTC)


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def r1(x: float) -> float:
    return round(x, 1)


def prov(origin="replay", provider="fixture:diwali_2025", resolution="station", observed=None, generated=None,
         averaging="1h", quality=None, unc=None, simulated=False, lineage=None) -> dict:
    p = {"origin": origin, "provider": provider, "is_simulated": simulated, "generated_at": iso(generated or T_DIWALI),
         "resolution": resolution, "lineage": lineage or ["intel-stub-fixture"]}
    if observed:
        p["observed_at"] = iso(observed)
    if averaging:
        p["averaging_period"] = averaging
    if quality is not None:
        p["quality_score"] = quality
    if unc:
        p["uncertainty"] = unc
    return p


# ---------- places
WARDS = {
    "kukatpally": {"name": "Kukatpally", "lat": 17.4849, "lng": 78.4138, "population": 318000},
    "sanathnagar": {"name": "Sanathnagar", "lat": 17.4560, "lng": 78.4430, "population": 162000},
    "malkajgiri": {"name": "Malkajgiri", "lat": 17.4534, "lng": 78.5287, "population": 241000},
    "uppal": {"name": "Uppal", "lat": 17.4018, "lng": 78.5602, "population": 228000},
}
STATIONS = [
    {"id": "ls_kukatpally_01", "name": "Kukatpally KPHB (low-cost, simulated)", "lat": 17.4935, "lng": 78.3990,
     "ward_id": "kukatpally", "kind": "simulated", "provider": "sensor-sim", "is_simulated": True, "health": "ok"},
    {"id": "ls_kukatpally_02", "name": "Kukatpally Y-junction (low-cost, simulated)", "lat": 17.4800, "lng": 78.4210,
     "ward_id": "kukatpally", "kind": "simulated", "provider": "sensor-sim", "is_simulated": True, "health": "ok"},
    {"id": "sanathnagar_tspcb", "name": "Sanathnagar (reference)", "lat": 17.4560, "lng": 78.4430,
     "ward_id": "sanathnagar", "kind": "reference", "provider": "openaq", "is_simulated": False, "health": "ok"},
    {"id": "ls_sanathnagar_03", "name": "Sanathnagar Erragadda (low-cost, simulated)", "lat": 17.4590, "lng": 78.4340,
     "ward_id": "sanathnagar", "kind": "simulated", "provider": "sensor-sim", "is_simulated": True,
     "health": "flatline"},
]
KKP = WARDS["kukatpally"]


# ---------- CPCB PM2.5 sub-index (24 h breakpoints) — fixture helper only; A owns the NAQI engine
PM25_BP = [(0, 30, 0, 50), (31, 60, 51, 100), (61, 90, 101, 200), (91, 120, 201, 300), (121, 250, 301, 400),
           (251, 380, 401, 500)]
BANDS = [(50, "good"), (100, "satisfactory"), (200, "moderate"), (300, "poor"), (400, "very_poor"), (500, "severe")]


def pm25_index(c: float) -> float:
    c = max(0.0, c)
    for lo, hi, ilo, ihi in PM25_BP:
        if c <= hi + 0.999:
            return round(ilo + (ihi - ilo) * (min(c, hi) - lo) / (hi - lo))
    return 500.0


def band(v: float) -> str:
    for edge, name in BANDS:
        if v <= edge:
            return name
    return "severe"


# ---------- diwali concentration shape (µg/m³), hours relative to T_DIWALI
def pm25_at(h: float, base=58.0, peak=212.0) -> float:
    spike = peak * math.exp(-((h - 0.5) ** 2) / 4.5) if h > -6 else 0.0
    diurnal = 12 * math.sin((h + 8) / 24 * 2 * math.pi)
    return max(8.0, base + diurnal + spike)


SPECIES = {  # pollutant: (unit, factor of pm25 shape, baseline)
    "pm25": ("ug/m3", 1.0, 0), "pm10": ("ug/m3", 1.28, 18), "no2": ("ug/m3", 0.22, 14),
    "so2": ("ug/m3", 0.05, 6), "co": ("mg/m3", 0.011, 0.5), "o3": ("ug/m3", -0.08, 34),
}


def value_at(p: str, h: float, scale=1.0) -> float:
    unit, f, b = SPECIES[p]
    v = b + f * pm25_at(h) * scale
    if p == "o3":
        v = max(6.0, 34 + f * pm25_at(h))
    return round(max(0.1, v * (1 + rng.uniform(-0.03, 0.03))), 2 if p == "co" else 1)


def reading(st: dict, p: str, at: datetime, v: float, episode="diwali_2025") -> dict:
    origin = "replay"
    quality = 0.62 if st["is_simulated"] else 0.93
    return {"station_id": st["id"], "pollutant": p, "value": v, "unit": SPECIES[p][0],
            "provenance": prov(origin, f"fixture:{episode}", "station", observed=at, generated=at, quality=quality,
                               simulated=st["is_simulated"],
                               unc={"kind": "quality", "level": "medium" if st["is_simulated"] else "high",
                                    "note": "simulated low-cost sensor" if st["is_simulated"] else "reference station"},
                               lineage=["intel-stub-fixture", st["provider"]])}


def build_ports() -> dict:
    out: dict = {"stations": STATIONS}
    # readings: last 24 h for the three Kukatpally-area stations, all six pollutants
    rows, series = [], []
    scale = {"ls_kukatpally_01": 1.06, "ls_kukatpally_02": 0.97, "sanathnagar_tspcb": 0.81, "ls_sanathnagar_03": 0.0}
    for st in STATIONS:
        for k in range(-23, 1):
            at = T_DIWALI + timedelta(hours=k)
            for p in SPECIES:
                if st["health"] == "flatline":
                    v = 41.0 if p == "pm25" else 55.0 if p == "pm10" else 1.0 if p == "co" else 10.0
                else:
                    v = value_at(p, k, scale[st["id"]])
                row = reading(st, p, at, v)
                series.append(row)
                if k >= -5:
                    rows.append(row)
    out["readings_near"] = rows
    out["series"] = series

    peak_sub = pm25_index(196.0)
    naqi = {"value": peak_sub, "band": band(peak_sub), "dominant": "pm25", "sufficient": True,
            "sub_indices": {"pm25": peak_sub, "pm10": 218.0, "no2": 52.0, "so2": 9.0, "co": 88.0, "o3": 19.0},
            "provenance": prov("replay", "fixture:diwali_2025", "ward", observed=T_DIWALI, averaging="24h",
                               quality=0.81, unc={"kind": "quality", "level": "medium",
                                                  "note": "2 simulated + 1 reference station"})}
    out["naqi_now"] = {"_default": naqi, "kukatpally": naqi}

    # wind: 24 h hourly, calm and northerly-to-north-westerly at night, low boundary layer
    wind = []
    for k in range(-23, 1):
        at = T_DIWALI + timedelta(hours=k)
        night = k >= -6
        wind.append({"temp_c": r1(24.5 - 0.4 * max(0, k + 4) + rng.uniform(-0.3, 0.3)),
                     "rh": r1(62 + 1.5 * max(0, k + 4)), "wind_speed_ms": r1(0.4 + rng.uniform(0, 0.3)) if night
                     else r1(2.4 + rng.uniform(-0.4, 0.4)),
                     "wind_dir_deg": float(round(318 + rng.uniform(-15, 15))), "pressure_hpa": r1(1011.8 + 0.05 * k),
                     "blh_m": float(round(140 + rng.uniform(-15, 15))) if night else float(round(650 + 40 * math.sin(k))),
                     "precip_mm": 0.0,
                     "provenance": prov("replay", "fixture:diwali_2025/open-meteo-weather", "grid-11km",
                                        observed=at, generated=at, averaging="1h")})
    out["wind_history"] = wind
    out["weather_at"] = wind[-1]

    # fires: none near Kukatpally in 24 h; one far-away farm fire (outside 25 km)
    out["fires_near"] = [{"id": "firms_20251020_0815_a", "lat": 17.92, "lng": 78.11,
                          "detected_at": iso(T_DIWALI - timedelta(hours=8)), "frp": 6.4, "confidence": "nominal",
                          "provenance": prov("replay", "fixture:diwali_2025/nasa-firms", "grid-1km",
                                             observed=T_DIWALI - timedelta(hours=8), averaging=None)}]

    def pt(name, kind, lat, lng, **props):
        return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [lng, lat]},
                "properties": {"name": name, "kind": kind, "source": "osm", **props}}

    def line(name, kind, coords):
        return {"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[b, a] for a, b in coords]},
                "properties": {"name": name, "kind": kind, "source": "osm"}}

    out["features_near"] = {"type": "FeatureCollection", "features": [
        line("NH65 Mumbai Highway (KPHB stretch)", "roads_major", [(17.4890, 78.3900), (17.4840, 78.4100), (17.4790, 78.4300)]),
        line("JNTU–Hitech City Road", "roads_major", [(17.4950, 78.3920), (17.4700, 78.3850)]),
        pt("Construction site (OSM landuse=construction)", "construction", 17.4920, 78.4060),
        pt("Construction site (OSM landuse=construction)", "construction", 17.4990, 78.4180),
        pt("Balanagar industrial area (OSM landuse=industrial)", "industrial", 17.4700, 78.4470),
        pt("Government school, KPHB", "school", 17.4875, 78.3965),
        pt("Area hospital, Kukatpally", "hospital", 17.4840, 78.4120),
    ]}

    # forecast: next 24 h, PM2.5 ward forecast with interval + CAMS + persistence
    points = []
    for h in range(1, 25):
        p50 = pm25_at(h) * 0.97
        width = 0.18 + 0.012 * h
        points.append({"valid_at": iso(T_DIWALI + timedelta(hours=h)), "horizon_h": h, "p10": r1(p50 * (1 - width)),
                       "p50": r1(p50), "p90": r1(p50 * (1 + width * 1.3)), "cams": r1(pm25_at(h) * 0.71 + 9),
                       "persistence": r1(pm25_at(0))})
    out["forecast"] = {"target": {"kind": "ward", "id": "kukatpally"}, "pollutant": "pm25", "issued_at": iso(T_DIWALI),
                       "model_version": "vayunetra-forecast@v1-fixture", "points": points,
                       "drivers": [{"feature": "pm25_lag_1h", "impact": 38.2}, {"feature": "festival_diwali", "impact": 21.5},
                                   {"feature": "blh_m", "impact": -9.8}, {"feature": "wind_speed_ms", "impact": -6.1}],
                       "provenance": prov("forecast", "fixture:diwali_2025/vayunetra-forecast@v1", "ward",
                                          averaging="1h", unc={"kind": "interval", "note": "p10–p90"})}
    out["episode"] = {"kukatpally": {
        "ward_id": "kukatpally", "threshold": 200, "probability": 0.82, "start_at": iso(T_DIWALI - timedelta(hours=1)),
        "peak_at": iso(T_DIWALI + timedelta(hours=1)), "peak_value": 312, "duration_h": 9, "graded_stage": "II",
        "provenance": prov("forecast", "fixture:diwali_2025/vayunetra-forecast@v1", "ward", averaging="24h",
                           unc={"kind": "interval", "low": 0.7, "high": 0.9, "note": "episode probability"})}}

    lat, lng = KKP["lat"], KKP["lng"]
    d = 0.012
    out["hotspots"] = [{
        "id": "hs_kukatpally_1", "centroid": [lng, lat],          # GeoJSON order (A's contract note)
        "polygon": {"type": "Polygon", "coordinates": [[[lng - d, lat - d], [lng + d, lat - d], [lng + d, lat + d],
                                                        [lng - d, lat + d], [lng - d, lat - d]]]},
        "ward_ids": ["kukatpally"], "peak_pm25": 224.0, "duration_h": 4, "severity": "severe",
        "exposure_priority": 0.87,
        "factors": [{"name": "severity", "value": 0.9, "weight": 0.35}, {"name": "duration", "value": 0.5, "weight": 0.2},
                    {"name": "population", "value": 0.95, "weight": 0.3}, {"name": "sensitive_sites", "value": 0.8, "weight": 0.15}],
        "sensitive_sites": [{"kind": "school", "name": "Government school, KPHB"},
                            {"kind": "hospital", "name": "Area hospital, Kukatpally"}],
        "provenance": prov("interpolated", "fixture:diwali_2025/vayunetra-idw", "grid-1km", observed=T_DIWALI,
                           unc={"kind": "interval", "low": 188, "high": 251, "note": "IDW leave-one-out error"})}]

    # ward series + weather-normalised trend for verification (Bhogi, Malkajgiri vs Uppal), 72 h
    def ward_rows(ward, pre, post, t0, provider):
        rows = []
        for k in range(-48, 24):
            at = t0 + timedelta(hours=k)
            v = (pre if k < 0 else post) + 10 * math.sin(k / 24 * 2 * math.pi) + rng.uniform(-4, 4)
            rows.append({"station_id": f"ward:{ward}", "pollutant": "pm25", "value": r1(v), "unit": "ug/m3",
                         "provenance": prov("replay", provider, "ward", observed=at, generated=at, quality=0.8)})
        return rows

    out["ward_series"] = {"_default": ward_rows("kukatpally", 64, 61, T_DIWALI, "fixture:diwali_2025"),
                          "malkajgiri": ward_rows("malkajgiri", 118, 86, T_BHOGI, "fixture:bhogi_2026"),
                          "uppal": ward_rows("uppal", 92, 88, T_BHOGI, "fixture:bhogi_2026")}

    def wn(ward, level, t0):
        pts = []
        for k in range(-48, 24):
            v = level - (0.35 * k if k > 0 else 0)
            pts.append({"valid_at": iso(t0 + timedelta(hours=k)), "horizon_h": 0, "p10": r1(v - 7), "p50": r1(v),
                        "p90": r1(v + 7)})
        return pts

    out["weather_normalised"] = {"_default": wn("kukatpally", 62, T_DIWALI), "malkajgiri": wn("malkajgiri", 104, T_BHOGI)}
    out["replay_clock"] = {"clock": iso(T_DIWALI), "episode_id": "diwali_2025"}
    return out


# ---------- API fixtures
def ev(i, kind, summary, supports, contradicts, value=None, unit=None, at=None, origin="modelled", provider=None,
       lat=None, lng=None, strength=None, simulated=False):
    e = {"id": f"ev_{i}", "kind": kind, "summary": summary, "supports": supports, "contradicts": contradicts,
         "provenance": prov(origin, provider or "vayunetra-evidence@v1", "station", observed=at or T_DIWALI,
                            generated=T_DIWALI + timedelta(minutes=2), averaging=None, simulated=simulated,
                            unc={"kind": "strength", "level": strength} if strength else None,
                            lineage=["intel-stub-fixture", "fixture:diwali_2025"])}
    if value is not None:
        e["value"] = value
    if unit:
        e["unit"] = unit
    if lat is not None:
        e["lat"], e["lng"] = lat, lng
    return e


DIWALI_EVIDENCE = [
    ev(1, "pollutant_ratio", "PM2.5/PM10 ratio is 0.78 at the peak hour, typical of combustion rather than coarse dust.",
       ["biomass_burning", "waste_burning", "traffic", "other"], ["construction_dust", "road_dust", "natural_dust"],
       0.78, "ratio", strength="high"),
    ev(2, "timing", "The rise starts at 19:30 IST on Diwali night and peaks between 21:00 and 23:00 IST.",
       ["other"], ["construction_dust"], 3.0, "h", strength="medium"),
    ev(3, "wind", "Wind is calm (0.9 m/s) from the north-west with a 140 m boundary layer: pollution is trapped locally.",
       [], ["regional_transport"], 0.9, "m/s", origin="replay", provider="fixture:diwali_2025/open-meteo-weather",
       strength="high"),
    ev(4, "trajectory", "The 6 h back-trajectory stays within 4 km of the ward, so the air mass is local.",
       [], ["regional_transport"], 4.0, "km", strength="medium"),
    ev(5, "fire", "NASA FIRMS shows no active fire within 25 km in the last 24 h.",
       [], ["biomass_burning"], 0.0, "fires", origin="replay", provider="fixture:diwali_2025/nasa-firms",
       strength="high"),
    ev(6, "traffic", "Simulated traffic load on NH65 is 1.3 times the usual evening level.",
       ["traffic"], [], 1.3, "x", origin="simulated", provider="traffic-sim", strength="low", simulated=True,
       lat=17.4840, lng=78.4100),
    ev(7, "neighbour_station", "The Sanathnagar reference station also rose 2.4 times its 72 h median, so the spike is not a sensor fault.",
       [], [], 2.4, "x", origin="replay", provider="fixture:diwali_2025/openaq", strength="high",
       lat=17.4560, lng=78.4430),
    ev(8, "land_use", "Two OSM construction sites lie within 1.5 km upwind (north-west).",
       ["construction_dust"], [], 2.0, "sites", origin="observed", provider="osm", strength="low",
       lat=17.4920, lng=78.4060),
    ev(9, "citizen_report", "Three citizen reports of firecracker smoke within 2 km in the last 2 h.",
       ["other"], [], 3.0, "reports", origin="observed", provider="citizen-reports", strength="medium",
       lat=17.4870, lng=78.4090),
    ev(10, "pollutant_ratio", "CO rose to 2.6 mg/m³ together with PM2.5, which points to combustion.",
       ["traffic", "biomass_burning", "waste_burning", "other"], [], 2.6, "mg/m3", strength="medium"),
]

DIWALI_HYPOTHESES = [
    {"source": "other", "rank": 1, "contribution_low": 45, "contribution_high": 65, "strength": "high",
     "evidence_for": ["ev_1", "ev_2", "ev_9", "ev_10"], "evidence_against": [],
     "missing": ["Chemical speciation (potassium, metals) to confirm firecracker smoke"],
     "explanation": "Leading hypothesis: festival firecracker smoke is the probable source. Evidence suggests combustion "
                    "(ratio 0.78 [ev_1], CO 2.6 mg/m³ [ev_10]) timed with Diwali night [ev_2] and matching citizen reports [ev_9]."},
    {"source": "traffic", "rank": 2, "contribution_low": 15, "contribution_high": 30, "strength": "medium",
     "evidence_for": ["ev_6", "ev_10", "ev_1"], "evidence_against": ["ev_2"],
     "missing": ["Measured traffic counts (current load is simulated)"],
     "explanation": "Traffic is a probable contributor: simulated load is 1.3 times usual [ev_6] and CO co-rose [ev_10]."},
    {"source": "waste_burning", "rank": 3, "contribution_low": 5, "contribution_high": 15, "strength": "low",
     "evidence_for": ["ev_1"], "evidence_against": ["ev_5"], "missing": ["Citizen photos of open burning"],
     "explanation": "Waste burning is possible but weakly supported: combustion ratio [ev_1], no satellite fire [ev_5]."},
    {"source": "construction_dust", "rank": 4, "contribution_low": 0, "contribution_high": 8, "strength": "low",
     "evidence_for": ["ev_8"], "evidence_against": ["ev_1", "ev_2"], "missing": ["PM10 rise without PM2.5 rise"],
     "explanation": "Construction dust is unlikely: sites are upwind [ev_8] but the fine-particle ratio argues against it [ev_1]."},
]

ACTIONS = [
    {"id": "act_burning_patrol", "name": "Night patrol against open and waste burning", "targets": ["waste_burning", "biomass_burning", "other"],
     "effect_low": 0.10, "effect_high": 0.25, "cost_inr": 150000, "lead_time_h": 2, "department": "GHMC Enforcement",
     "is_assumption": True, "note": "Fixture assumption: share of the targeted sources' contribution removed while active."},
    {"id": "act_ban_notice", "name": "Open-burning and firecracker time-limit notice", "targets": ["other", "waste_burning"],
     "effect_low": 0.05, "effect_high": 0.15, "cost_inr": 50000, "lead_time_h": 1, "department": "Hyderabad Police",
     "is_assumption": True, "note": "Fixture assumption based on compliance with festival time windows."},
    {"id": "act_traffic_diversion", "name": "Divert through traffic off the NH65 KPHB stretch", "targets": ["traffic"],
     "effect_low": 0.10, "effect_high": 0.20, "cost_inr": 200000, "lead_time_h": 3, "department": "Traffic Police",
     "is_assumption": True, "note": "Fixture assumption: diverted share of evening traffic."},
    {"id": "act_heavy_vehicle_restriction", "name": "Restrict heavy vehicles 20:00–02:00", "targets": ["traffic", "road_dust"],
     "effect_low": 0.08, "effect_high": 0.18, "cost_inr": 120000, "lead_time_h": 4, "department": "Traffic Police",
     "is_assumption": True, "note": "Fixture assumption: heavy-vehicle share of traffic emissions."},
    {"id": "act_water_sprinkling", "name": "Water sprinkling on major roads", "targets": ["road_dust", "construction_dust"],
     "effect_low": 0.15, "effect_high": 0.30, "cost_inr": 300000, "lead_time_h": 2, "department": "GHMC Sanitation",
     "is_assumption": True, "note": "Fixture assumption: dust suppression on treated roads for about 4 h."},
    {"id": "act_public_advisory", "name": "Public health advisory (en/hi/te)", "targets": [],
     "effect_low": 0.0, "effect_high": 0.0, "cost_inr": 10000, "lead_time_h": 0.5, "department": "GHMC Health",
     "is_assumption": True, "note": "Reduces exposure, not emissions; counted in the protected-exposure objective."},
]
ACT = {a["id"]: a for a in ACTIONS}
HYP = {h["source"]: h for h in DIWALI_HYPOTHESES}
BASELINE = 196.0


def scenario(action_ids: list[str]) -> dict:
    """Interval arithmetic used only to make fixture numbers consistent (B8 implements the engine)."""
    per, lo_tot, hi_tot = [], 0.0, 0.0
    for aid in action_ids:
        a = ACT[aid]
        lo = sum(HYP[s]["contribution_low"] / 100 * a["effect_low"] * BASELINE for s in a["targets"] if s in HYP)
        hi = sum(HYP[s]["contribution_high"] / 100 * a["effect_high"] * BASELINE for s in a["targets"] if s in HYP)
        per.append({"action_id": aid, "low": r1(lo), "high": r1(hi)})
        lo_tot, hi_tot = lo_tot + lo, hi_tot + hi
    pts = []
    fc = build_ports_cache["forecast"]["points"]
    for p in fc:
        f_lo, f_hi = lo_tot / BASELINE, hi_tot / BASELINE
        mid = (f_lo + f_hi) / 2
        pts.append({"valid_at": p["valid_at"], "horizon_h": p["horizon_h"], "p10": r1(p["p10"] * (1 - f_hi)),
                    "p50": r1(p["p50"] * (1 - mid)), "p90": r1(p["p90"] * (1 - f_lo))})
    return {"baseline_pm25": BASELINE, "immediate": {"low": r1(lo_tot), "high": r1(hi_tot)}, "forecast_impact": pts,
            "naqi_after": {"low": pm25_index(BASELINE - hi_tot), "high": pm25_index(BASELINE - lo_tot)},
            "per_action": per,
            "assumptions": ["Effects are assumptions from the action catalogue (is_assumption=true).",
                            "Contribution ranges come from the evidence-weighted attribution, not measured apportionment.",
                            "Forecast impact applies the reduction after each action's lead time."]}


def portfolio(pid, budget, objective, action_ids, greedy):
    sc = scenario(action_ids)
    gsc = scenario(greedy)
    return {"id": pid, "incident_id": "inc_diwali_kkp", "budget_inr": budget, "objective": objective,
            "actions": action_ids, "total_cost_inr": sum(ACT[a]["cost_inr"] for a in action_ids), "scenario": sc,
            "method": "lp", "greedy_comparison": {"actions": greedy,
                                                  "reduction_mid": r1((gsc["immediate"]["low"] + gsc["immediate"]["high"]) / 2)}}


def steps(t0: datetime, script: list[tuple]) -> list[dict]:
    out, t = [], t0
    for i, row in enumerate(script, start=1):
        agent, kind, *rest = row
        tool = rest[0] if len(rest) > 0 else None
        inp = rest[1] if len(rest) > 1 else None
        outp = rest[2] if len(rest) > 2 else None
        ms = rest[3] if len(rest) > 3 else None
        t = t + timedelta(milliseconds=(ms or 150) + 120)
        s = {"seq": i, "agent": agent, "kind": kind, "at": iso(t) if t.microsecond == 0 else
             t.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")}
        if tool:
            s["tool"] = tool
        if inp is not None:
            s["input"] = inp
        if outp is not None:
            s["output"] = outp
        if ms is not None:
            s["ms"] = ms
            s["ok"] = True
        out.append(s)
    return out


LL = {"lat": KKP["lat"], "lng": KKP["lng"]}
DIWALI_SCRIPT = [
    ("supervisor", "step_started", None, None, {"plan": ["data_agent", "sensor_validation", "parallel", "mitigation_agent", "verifier"]}),
    ("data_agent", "step_started"),
    ("data_agent", "tool_called", "get_readings", {**LL, "radius_km": 5, "hours": 6}),
    ("data_agent", "tool_result", "get_readings", None, {"readings": 108, "stations": 3}, 84),
    ("data_agent", "tool_called", "get_weather", LL),
    ("data_agent", "tool_result", "get_weather", None, {"wind_speed_ms": 0.9, "blh_m": 140}, 61),
    ("data_agent", "tool_called", "get_fires", {**LL, "radius_km": 25, "hours": 24}),
    ("data_agent", "tool_result", "get_fires", None, {"fires": 0, "evidence": ["ev_5"]}, 47),
    ("sensor_validation", "step_started"),
    ("sensor_validation", "tool_called", "get_station_health", {"station_ids": ["ls_kukatpally_01", "ls_kukatpally_02", "sanathnagar_tspcb"]}),
    ("sensor_validation", "tool_result", "get_station_health", None, {"ok": 3, "faults": 0}, 38),
    ("sensor_validation", "finding", None, None, {"real_event": True, "evidence": ["ev_7"]}),
    ("weather_transport", "step_started"),
    ("source_attribution", "step_started"),
    ("forecast_agent", "step_started"),
    ("weather_transport", "tool_called", "back_trajectory", {**LL, "hours": 6}),
    ("source_attribution", "tool_called", "nearby_features", {**LL, "radius_km": 2, "kinds": ["roads_major", "construction", "industrial"]}),
    ("forecast_agent", "tool_called", "forecast", {"kind": "ward", "id": "kukatpally", "pollutant": "pm25"}),
    ("weather_transport", "tool_result", "back_trajectory", None, {"max_distance_km": 4.0, "evidence": ["ev_3", "ev_4"]}, 112),
    ("source_attribution", "tool_result", "nearby_features", None, {"roads_major": 2, "construction": 2, "industrial": 1, "evidence": ["ev_8"]}, 95),
    ("forecast_agent", "tool_result", "forecast", None, {"points": 24, "peak_p50": 205.6}, 140),
    ("source_attribution", "tool_called", "traffic_load", {"road": "NH65 KPHB"}),
    ("source_attribution", "tool_result", "traffic_load", None, {"ratio": 1.3, "simulated": True, "evidence": ["ev_6"]}, 22),
    ("source_attribution", "tool_called", "citizen_reports_near", {**LL, "radius_km": 2, "hours": 2}),
    ("source_attribution", "tool_result", "citizen_reports_near", None, {"reports": 3, "evidence": ["ev_9"]}, 31),
    ("forecast_agent", "tool_called", "episode_risk", {"ward_id": "kukatpally"}),
    ("forecast_agent", "tool_result", "episode_risk", None, {"probability": 0.82, "graded_stage": "II"}, 44),
    ("source_attribution", "hypothesis_ranked", None, None, {"leading": "other", "ranked": ["other", "traffic", "waste_burning", "construction_dust"]}),
    ("mitigation_agent", "step_started"),
    ("mitigation_agent", "tool_called", "optimise", {"budget_inr": 300000, "max_lead_time_h": 4}),
    ("mitigation_agent", "tool_result", "optimise", None, {"portfolio_id": "pf_diwali_300k"}, 210),
    ("mitigation_agent", "tool_called", "optimise", {"budget_inr": 600000, "max_lead_time_h": 4}),
    ("mitigation_agent", "tool_result", "optimise", None, {"portfolio_id": "pf_diwali_600k"}, 198),
    ("verifier", "step_started"),
    ("verifier", "verifier_decision", None, None, {"ok": True, "checked_claims": 4, "loops": 0}),
    ("human_approval", "awaiting_approval", None, None, {"portfolios": ["pf_diwali_300k", "pf_diwali_600k"]}),
]
REPORTER_SCRIPT = [
    ("reporter", "step_started"),
    ("reporter", "tool_called", "search_regulations", {"query": "festival firecracker time limits PM2.5 standard"}),
    ("reporter", "tool_result", "search_regulations", None, {"chunks": 3}, 120),
    ("reporter", "report_ready", None, None, {"report_id": "rep_diwali_kkp"}),
    ("supervisor", "run_finished"),
]

CITATIONS = [
    {"title": "CPCB National Ambient Air Quality Standards (2009)", "url": "https://cpcb.nic.in/uploads/National_Ambient_Air_Quality_Standards.pdf"},
    {"title": "CPCB National Air Quality Index", "url": "https://cpcb.nic.in/National-Air-Quality-Index/"},
    {"title": "WHO global air quality guidelines (2021)", "url": "https://www.who.int/publications/i/item/9789240034228"},
]
DIWALI_ALERT = {
    "en": "Kukatpally: air quality is very poor tonight (NAQI 359). Avoid outdoor activity and keep windows closed.",
    "hi": "कुकटपल्ली: आज रात वायु गुणवत्ता बहुत खराब है (NAQI 359)। बाहर की गतिविधि से बचें और खिड़कियाँ बंद रखें।",
    "te": "కూకట్‌పల్లి: ఈ రాత్రి గాలి నాణ్యత చాలా పేలవంగా ఉంది (NAQI 359). బయటి కార్యకలాపాలను నివారించండి, కిటికీలు మూసి ఉంచండి.",
}
BHOGI_ALERT = {
    "en": "Malkajgiri: air quality is poor this morning because of Bhogi bonfires (NAQI 248). Limit outdoor activity.",
    "hi": "मलकाजगिरी: भोगी अलाव के कारण आज सुबह वायु गुणवत्ता खराब है (NAQI 248)। बाहर की गतिविधि सीमित करें।",
    "te": "మల్కాజ్‌గిరి: భోగి మంటల వల్ల ఈ ఉదయం గాలి నాణ్యత పేలవంగా ఉంది (NAQI 248). బయటి కార్యకలాపాలను తగ్గించండి.",
}


def build_api(ports: dict) -> dict:
    out: dict = {}
    diwali_event = {"id": "evt_diwali_kkp_20251020", "ward_id": "kukatpally", "lat": 17.4849, "lng": 78.4138,
                    "pollutant": "pm25", "value": 224.0, "baseline": 61.0, "z": 6.8, "detected_at": iso(T_DIWALI),
                    "station_ids": ["ls_kukatpally_01", "ls_kukatpally_02", "sanathnagar_tspcb"], "severity": "severe",
                    "is_replay": True}
    out["pollution_event"] = diwali_event

    inc_diwali = {"id": "inc_diwali_kkp", "kind": "spike", "ward_id": "kukatpally", "lat": 17.4849, "lng": 78.4138,
                  "pollutant": "pm25", "peak_value": 224.0, "detected_at": iso(T_DIWALI), "status": "awaiting_approval",
                  "severity": "severe", "is_replay": True, "investigation_id": "inv_diwali_kkp",
                  "summary": "Diwali-night PM2.5 spike in Kukatpally; leading hypothesis: festival firecracker smoke (45–65 %)."}
    inc_bhogi = {"id": "inc_bhogi_mkg", "kind": "spike", "ward_id": "malkajgiri", "lat": 17.4534, "lng": 78.5287,
                 "pollutant": "pm25", "peak_value": 171.0, "detected_at": iso(T_BHOGI), "status": "closed",
                 "severity": "warning", "is_replay": True, "investigation_id": "inv_bhogi_mkg",
                 "summary": "Bhogi-morning bonfire smoke in Malkajgiri; burning patrol assigned; verified reduction."}
    inc_fault = {"id": "inc_fault_snt", "kind": "spike", "ward_id": "sanathnagar", "lat": 17.4590, "lng": 78.4340,
                 "pollutant": "pm25", "peak_value": 41.0, "detected_at": iso(T_FAULT), "status": "dismissed",
                 "severity": "warning", "is_replay": True, "investigation_id": "inv_fault_snt",
                 "summary": "Dismissed: low-cost sensor ls_sanathnagar_03 is flatlined; neighbours show no rise."}
    out["incidents"] = [inc_diwali, inc_bhogi, inc_fault]

    pf1 = portfolio("pf_diwali_300k", 300000, "reduction", ["act_burning_patrol", "act_ban_notice", "act_public_advisory"],
                    ["act_ban_notice", "act_public_advisory", "act_heavy_vehicle_restriction"])
    pf2 = portfolio("pf_diwali_600k", 600000, "reduction",
                    ["act_burning_patrol", "act_ban_notice", "act_traffic_diversion", "act_heavy_vehicle_restriction",
                     "act_public_advisory"],
                    ["act_ban_notice", "act_public_advisory", "act_heavy_vehicle_restriction", "act_burning_patrol"])
    inv_diwali = {"id": "inv_diwali_kkp", "incident_id": "inc_diwali_kkp", "status": "awaiting_approval",
                  "steps": steps(T_DIWALI + timedelta(seconds=5), DIWALI_SCRIPT), "evidence": DIWALI_EVIDENCE,
                  "hypotheses": DIWALI_HYPOTHESES, "forecast": ports["forecast"],
                  "episode": ports["episode"]["kukatpally"], "portfolios": [pf1, pf2]}
    out["reporter_steps"] = steps(T_DIWALI + timedelta(minutes=20), REPORTER_SCRIPT)
    out["report_template"] = {
        "id": "rep_diwali_kkp", "incident_id": "inc_diwali_kkp", "citations": CITATIONS, "alerts": DIWALI_ALERT,
        "markdown": "## Situation\nPM2.5 reached 224.0 µg/m³ in Kukatpally on Diwali night (replay), severity severe.\n\n"
                    "## Probable sources\n- Leading hypothesis: festival firecracker smoke — evidence-weighted contribution 45–65 %, strength high.\n"
                    "- Alternative 2: traffic — 15–30 %, strength medium.\n- Alternative 3: waste burning — 5–15 %, strength low.\n\n"
                    "## Approved actions\nSee assignments.\n\n## Expected outcome\nShown as a range in the approved portfolio.\n\n"
                    "## Public advisory\nAvoid outdoor activity and keep windows closed tonight.\n\n"
                    "## Basis\n[R1] CPCB National Ambient Air Quality Standards (2009) · [R2] CPCB National Air Quality Index · "
                    "[R3] WHO global air quality guidelines (2021)"}
    out["investigations"] = [inv_diwali, _bhogi_investigation(), _fault_investigation()]
    out["actions"] = ACTIONS
    out["scenario"] = pf1["scenario"]
    out["assignments"] = [
        {"id": "asg_bhogi_1", "incident_id": "inc_bhogi_mkg", "action_id": "act_burning_patrol",
         "department": "GHMC Enforcement", "deadline": iso(T_BHOGI + timedelta(hours=3)), "status": "done"},
        {"id": "asg_bhogi_2", "incident_id": "inc_bhogi_mkg", "action_id": "act_public_advisory",
         "department": "GHMC Health", "deadline": iso(T_BHOGI + timedelta(hours=1)), "status": "done"}]

    before = [{"valid_at": iso(T_BHOGI + timedelta(hours=k)), "horizon_h": 0, "p10": r1(84 + rng.uniform(-3, 3)),
               "p50": r1(92 + rng.uniform(-3, 3)), "p90": r1(100 + rng.uniform(-3, 3)), "observed": r1(118 + rng.uniform(-6, 6))}
              for k in range(-12, 0)]
    after = [{"valid_at": iso(T_BHOGI + timedelta(hours=k)), "horizon_h": 0, "p10": r1(80 + rng.uniform(-3, 3)),
              "p50": r1(88 + rng.uniform(-3, 3)), "p90": r1(96 + rng.uniform(-3, 3)), "observed": r1(86 + rng.uniform(-6, 6))}
             for k in range(3, 15)]
    out["verifications"] = [{
        "incident_id": "inc_bhogi_mkg", "method": "did", "treated_ward": "malkajgiri", "control_ward": "uppal",
        "effect": -27.6, "ci_low": -36.1, "ci_high": -18.4, "before": before, "after": after,
        "warnings": ["Post-action data come from the bhogi_2026 replay, not live readings.",
                     "Control ward pre-period correlation is 0.81 (best available match)."],
        "provenance": prov("modelled", "fixture:bhogi_2026/vayunetra-verification@v1", "ward", generated=T_BHOGI + timedelta(hours=15),
                           averaging="1h", unc={"kind": "interval", "low": -36.1, "high": -18.4, "note": "95 % bootstrap CI"},
                           lineage=["intel-stub-fixture", "fixture:bhogi_2026"])}]

    out["alerts"] = [
        {"id": "al_diwali_kkp_1", "audience": "citizen", "ward_id": "kukatpally", "kind": "incident", "severity": "severe",
         "message": DIWALI_ALERT, "created_at": iso(T_DIWALI + timedelta(minutes=25)), "incident_id": "inc_diwali_kkp"},
        {"id": "al_festival_city_1", "audience": "citizen", "ward_id": "kukatpally", "kind": "festival", "severity": "warning",
         "message": {"en": "Diwali tonight: air quality usually worsens after 19:00. Keep children and elderly indoors.",
                     "hi": "आज दिवाली: शाम 19:00 के बाद वायु गुणवत्ता आमतौर पर बिगड़ती है। बच्चों और बुज़ुर्गों को घर के अंदर रखें।",
                     "te": "ఈ రోజు దీపావళి: సాయంత్రం 19:00 తర్వాత గాలి నాణ్యత సాధారణంగా క్షీణిస్తుంది. పిల్లలు, వృద్ధులను ఇంట్లోనే ఉంచండి."},
         "created_at": iso(T_DIWALI - timedelta(hours=6))},
        {"id": "al_diwali_kkp_auth", "audience": "authority", "ward_id": "kukatpally", "kind": "episode", "severity": "severe",
         "message": {"en": "Episode risk 82 % in Kukatpally for the next 24 h (graded stage II).",
                     "hi": "कुकटपल्ली में अगले 24 घंटे के लिए प्रकरण जोखिम 82 % (श्रेणी II)।",
                     "te": "కూకట్‌పల్లిలో రాబోయే 24 గంటలకు ఎపిసోడ్ ప్రమాదం 82 % (దశ II)."},
         "created_at": iso(T_DIWALI + timedelta(minutes=4)), "incident_id": "inc_diwali_kkp"},
        {"id": "al_bhogi_mkg_1", "audience": "citizen", "ward_id": "malkajgiri", "kind": "incident", "severity": "warning",
         "message": BHOGI_ALERT, "created_at": iso(T_BHOGI + timedelta(minutes=40)), "incident_id": "inc_bhogi_mkg"},
    ]
    out["citizen_reports"] = [
        {"id": "rpt_kkp_001", "kind": "smoke", "lat": 17.4872, "lng": 78.4081, "text": "Lots of firecracker smoke near the park",
         "lang": "en", "created_at": iso(T_DIWALI - timedelta(minutes=50)), "status": "linked", "incident_id": "inc_diwali_kkp",
         "vision": {"label": "open_burning", "confidence": 0.71}},
        {"id": "rpt_kkp_002", "kind": "smoke", "lat": 17.4881, "lng": 78.4102, "text": "పొగ చాలా ఎక్కువగా ఉంది",
         "lang": "te", "created_at": iso(T_DIWALI - timedelta(minutes=35)), "status": "duplicate",
         "incident_id": "inc_diwali_kkp", "duplicate_of": "rpt_kkp_001"},
        {"id": "rpt_kkp_003", "kind": "burning", "lat": 17.4855, "lng": 78.4150, "lang": "hi",
         "text": "सड़क किनारे कचरा जल रहा है", "created_at": iso(T_DIWALI - timedelta(minutes=20)), "status": "checked",
         "vision": {"label": "unclear", "confidence": 0.34}},
    ]
    out["brief"] = {
        "id": "brief_20251020", "incident_id": "inc_diwali_kkp", "citations": CITATIONS[:2], "alerts": DIWALI_ALERT,
        "markdown": "# Hyderabad air brief — 20 Oct 2025 (replay)\n\n"
                    "- Kukatpally is the worst ward tonight: NAQI 359, very poor [S2].\n"
                    "- Episode risk for the next 24 h is 82 % (graded stage II).\n"
                    "- Leading hypothesis: festival firecracker smoke, evidence-weighted contribution 45–65 %.\n"
                    "- Awaiting approval: two action portfolios (₹3 lakh and ₹6 lakh).\n\n"
                    "Standards: PM2.5 24 h limit 60 µg/m³ [S1]."}
    now = iso(T_DIWALI)
    out["intel_metrics"] = [
        {"model": "attribution", "version": "stub", "metric": "top1_accuracy", "value": 0.0, "split": "fixture", "computed_at": now},
        {"model": "attribution", "version": "stub", "metric": "top3_accuracy", "value": 0.0, "split": "fixture", "computed_at": now},
        {"model": "agents", "version": "stub", "metric": "tool_selection_accuracy", "value": 0.0, "split": "fixture", "computed_at": now},
        {"model": "agents", "version": "stub", "metric": "evidence_citation_accuracy", "value": 0.0, "split": "fixture", "computed_at": now},
        {"model": "agents", "version": "stub", "metric": "unnecessary_calls_per_run", "value": 0.0, "split": "fixture", "computed_at": now},
        {"model": "agents", "version": "stub", "metric": "p50_latency_s", "value": 0.0, "split": "fixture", "computed_at": now},
    ]
    out["assistant"] = {
        "en": {"answer": "Air in Kukatpally got worse tonight mainly because of Diwali firecracker smoke trapped by calm wind. "
                         "The leading hypothesis is festival smoke (45–65 %), with traffic as an alternative (15–30 %) [inv_diwali_kkp]. "
                         "NAQI is 359, very poor [naqi_now].",
               "citations": ["naqi_now", "inv_diwali_kkp", "ev_1", "ev_3"], "tools_used": ["get_naqi", "incident_hypotheses", "get_wind"]},
        "hi": {"answer": "कुकटपल्ली में आज रात हवा मुख्य रूप से दिवाली के पटाखों के धुएँ से खराब हुई, जो शांत हवा में फँस गया। "
                         "प्रमुख अनुमान त्योहार का धुआँ (45–65 %) है, यातायात दूसरा संभावित स्रोत (15–30 %) [inv_diwali_kkp]। NAQI 359 है, बहुत खराब [naqi_now]।",
               "citations": ["naqi_now", "inv_diwali_kkp", "ev_1", "ev_3"], "tools_used": ["get_naqi", "incident_hypotheses", "get_wind"]},
        "te": {"answer": "ఈ రాత్రి కూకట్‌పల్లిలో గాలి ప్రధానంగా దీపావళి టపాసుల పొగ వల్ల, ప్రశాంతమైన గాలిలో చిక్కుకుపోవడంతో క్షీణించింది. "
                         "ప్రధాన పరికల్పన పండుగ పొగ (45–65 %), ట్రాఫిక్ మరొక సంభావ్య మూలం (15–30 %) [inv_diwali_kkp]. NAQI 359, చాలా పేలవం [naqi_now].",
               "citations": ["naqi_now", "inv_diwali_kkp", "ev_1", "ev_3"], "tools_used": ["get_naqi", "incident_hypotheses", "get_wind"]},
    }
    return out


def _bhogi_investigation() -> dict:
    ll = {"lat": 17.4534, "lng": 78.5287}
    script = [("supervisor", "step_started"), ("data_agent", "step_started"),
              ("data_agent", "tool_called", "get_readings", {**ll, "radius_km": 5, "hours": 6}),
              ("data_agent", "tool_result", "get_readings", None, {"readings": 72, "stations": 2}, 77),
              ("sensor_validation", "step_started"), ("sensor_validation", "finding", None, None, {"real_event": True}),
              ("source_attribution", "hypothesis_ranked", None, None, {"leading": "biomass_burning"}),
              ("verifier", "verifier_decision", None, None, {"ok": True, "loops": 0}),
              ("human_approval", "awaiting_approval"), ("reporter", "report_ready", None, None, {"report_id": "rep_bhogi_mkg"}),
              ("supervisor", "run_finished")]
    evidence = [
        {"id": "ev_b1", "kind": "timing", "summary": "Rise from 05:30 IST on Bhogi morning, matching bonfire timing.",
         "value": 2.0, "unit": "h", "supports": ["biomass_burning", "waste_burning"], "contradicts": ["traffic"],
         "provenance": prov("modelled", "vayunetra-evidence@v1", "station", generated=T_BHOGI, averaging=None,
                            unc={"kind": "strength", "level": "high"}, lineage=["intel-stub-fixture", "fixture:bhogi_2026"])},
        {"id": "ev_b2", "kind": "pollutant_ratio", "summary": "PM2.5/PM10 ratio 0.74 with CO rise: combustion.",
         "value": 0.74, "unit": "ratio", "supports": ["biomass_burning", "waste_burning"], "contradicts": ["road_dust"],
         "provenance": prov("modelled", "vayunetra-evidence@v1", "station", generated=T_BHOGI, averaging=None,
                            unc={"kind": "strength", "level": "high"}, lineage=["intel-stub-fixture", "fixture:bhogi_2026"])},
    ]
    hyps = [{"source": "biomass_burning", "rank": 1, "contribution_low": 50, "contribution_high": 70, "strength": "high",
             "evidence_for": ["ev_b1", "ev_b2"], "evidence_against": [], "missing": [],
             "explanation": "Leading hypothesis: Bhogi bonfires (biomass burning) [ev_b1] [ev_b2]."},
            {"source": "waste_burning", "rank": 2, "contribution_low": 10, "contribution_high": 25, "strength": "medium",
             "evidence_for": ["ev_b1", "ev_b2"], "evidence_against": [], "missing": ["Citizen photos"]}]
    return {"id": "inv_bhogi_mkg", "incident_id": "inc_bhogi_mkg", "status": "finished",
            "steps": steps(T_BHOGI + timedelta(seconds=5), script), "evidence": evidence, "hypotheses": hyps,
            "report": {"id": "rep_bhogi_mkg", "incident_id": "inc_bhogi_mkg", "citations": CITATIONS[:2], "alerts": BHOGI_ALERT,
                       "markdown": "## Situation\nPM2.5 reached 171.0 µg/m³ in Malkajgiri on Bhogi morning (replay).\n\n"
                                   "## Probable sources\n- Leading hypothesis: biomass burning (bonfires) — 50–70 %, strength high.\n\n"
                                   "## Approved actions\n- act_burning_patrol — GHMC Enforcement\n- act_public_advisory — GHMC Health\n\n"
                                   "## Basis\n[R1] CPCB NAAQS (2009) · [R2] CPCB National Air Quality Index"}}


def _fault_investigation() -> dict:
    script = [("supervisor", "step_started"), ("data_agent", "step_started"),
              ("sensor_validation", "step_started"),
              ("sensor_validation", "tool_called", "get_station_health", {"station_ids": ["ls_sanathnagar_03"]}),
              ("sensor_validation", "tool_result", "get_station_health", None, {"health": "flatline", "hours_constant": 9}, 33),
              ("sensor_validation", "finding", None, None, {"real_event": False, "reason": "flatlined low-cost sensor; neighbours show no rise"}),
              ("supervisor", "run_finished")]
    return {"id": "inv_fault_snt", "incident_id": "inc_fault_snt", "status": "finished",
            "steps": steps(T_FAULT + timedelta(seconds=5), script), "evidence": [], "hypotheses": []}


build_ports_cache: dict = {}


def write(group: str, name: str, data) -> None:
    d = ROOT / group
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main() -> None:
    assert pm25_index(BASELINE) == 359, "alert texts quote NAQI 359; update them with the baseline"
    ports = build_ports()
    build_ports_cache.update(ports)
    for k, v in ports.items():
        write("ports", k, v)
    for k, v in build_api(ports).items():
        write("api", k, v)
    print(f"fixtures written to {ROOT}")


if __name__ == "__main__":
    main()
