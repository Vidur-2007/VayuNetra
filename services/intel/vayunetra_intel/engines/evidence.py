"""Evidence fusion (B2): deterministic signals → Evidence with supports/contradicts → per-source evidence scores.

Same input → same evidence, ids and scores. No LLM. Every signal's value is copied from the tool data it is built
on, and its provenance lineage names those inputs (simulated inputs keep is_simulated=true).

Signals (spec B2):
- PM2.5/PM10 ratio: > 0.6 combustion, < 0.4 coarse dust
- NO2 + CO co-rise with rush-hour timing → traffic
- SO2 rise + industrial zone in the upwind sector → industry
- construction ≤ 1.5 km upwind + coarse PM → construction dust
- FIRMS fire upwind ≤ 24 h + CO → biomass/waste burning
- citizen reports ≤ 2 km
- regional rise without a local trigger + long trajectory → regional transport (AOD listed as missing)
- strong dry wind + coarse PM → natural dust (CAMS dust field listed as missing)
- major roads ≤ 1 km + coarse PM → road dust
- festival timing (Diwali fireworks, Bhogi bonfires) from a fixed public calendar
- a sharp rise outside rush hours (weak evidence against traffic)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from ..ports import parse_dt
from ..schemas import SOURCE_CATEGORIES, Evidence
from .geo import festival_at, is_rush_hour, ist_hour

COMBUSTION = ["traffic", "biomass_burning", "waste_burning", "household", "other"]
DUST = ["construction_dust", "road_dust", "natural_dust"]
WEIGHT = {"low": 0.5, "medium": 1.0, "high": 1.5}
CONTRA = 0.8                     # contradicting evidence counts 80 % of supporting evidence
TEMPERATURE = 1.0
PROVIDER = "vayunetra-evidence@v1"


def _num(x) -> float:
    return float(x) if isinstance(x, (int, float)) and not (isinstance(x, float) and math.isnan(x)) else math.nan


def _ok(x) -> bool:
    return isinstance(x, (int, float)) and not math.isnan(x)


# ---------- context
def build_context(*, clock: str, local: dict, regional: dict | None = None, wind: dict | None = None,
                  trajectory: dict | None = None, features: dict | None = None, fires: dict | None = None,
                  traffic: dict | None = None, citizen: dict | None = None,
                  inputs: dict[str, Any] | None = None) -> dict:
    """Plain-dict context from tool outputs (JSON-serialisable, so it can live in the LangGraph state).
    `inputs` maps signal inputs to the ids/provenance of the descriptive evidence they came from."""
    return {"clock": clock, "local": local or {}, "regional": regional or {}, "wind": wind or {},
            "trajectory": trajectory or {}, "features": features or {}, "fires": fires, "traffic": traffic,
            "citizen": citizen, "inputs": inputs or {}}


def _rise(ctx, p) -> float:
    return _num(((ctx["local"].get("pollutants") or {}).get(p) or {}).get("rise"))


def regional_frac(ctx) -> float:
    """Share of stations 5–15 km away (not in the local set) whose PM2.5 rose ≥ 1.5×."""
    reg = ctx["regional"].get("station_rise") or {}
    local = set(ctx["local"].get("stations") or [])
    far = {s: r for s, r in reg.items() if s not in local and r is not None}
    if not far:
        return math.nan
    return round(sum(1 for r in far.values() if r >= 1.5) / len(far), 2)


def _feature_items(ctx, kind, max_km, upwind_only=True):
    return [i for i in (ctx["features"].get("features") or [])
            if i.get("kind") == kind and i["distance_km"] <= max_km and (i.get("upwind") or not upwind_only)]


# ---------- numeric feature vector (shared with the attribution classifier, B3)
FEATURES = ["ratio_pm", "pm25_rise", "pm10_rise", "no2_rise", "co_rise", "so2_rise", "hour_sin", "hour_cos",
            "rush_hour", "night", "wind_speed", "calm_frac", "blh_low", "rh", "traj_km", "regional_frac",
            "construction_upwind", "industrial_upwind", "roads_major", "fires_upwind", "fires_near",
            "citizen_burning", "citizen_smoke", "citizen_dust", "traffic_ratio", "festival_fireworks",
            "festival_bonfire"]


def feature_vector(ctx: dict) -> dict[str, float]:
    clock = parse_dt(ctx["clock"])
    h = ist_hour(clock)
    fest = festival_at(clock)
    w, t = ctx["wind"], ctx["trajectory"]
    hours = w.get("hours") or 0
    fires, traffic, cit = ctx.get("fires"), ctx.get("traffic"), ctx.get("citizen")
    kinds = (cit or {}).get("kinds") or {}
    return {
        "ratio_pm": _num(ctx["local"].get("pm25_pm10_ratio")),
        "pm25_rise": _rise(ctx, "pm25"), "pm10_rise": _rise(ctx, "pm10"), "no2_rise": _rise(ctx, "no2"),
        "co_rise": _rise(ctx, "co"), "so2_rise": _rise(ctx, "so2"),
        "hour_sin": math.sin(2 * math.pi * h / 24), "hour_cos": math.cos(2 * math.pi * h / 24),
        "rush_hour": float(is_rush_hour(clock)), "night": float(h >= 22 or h < 5),
        "wind_speed": _num(w.get("mean_speed_ms")),
        "calm_frac": (w.get("calm_hours", 0) / hours) if hours else math.nan,
        "blh_low": float(w["min_blh_m"] < 300) if _ok(w.get("min_blh_m")) else math.nan,
        "rh": _num(w.get("rh")),
        "traj_km": _num(t.get("max_distance_km")),
        "regional_frac": regional_frac(ctx),
        "construction_upwind": float(len(_feature_items(ctx, "construction", 1.5))) if ctx["features"] else math.nan,
        "industrial_upwind": float(len(_feature_items(ctx, "industrial", 3.0))) if ctx["features"] else math.nan,
        "roads_major": float(len(_feature_items(ctx, "roads_major", 1.0, upwind_only=False))) if ctx["features"]
        else math.nan,
        "fires_upwind": float(fires["upwind_count"]) if fires else math.nan,
        "fires_near": float(fires["count"]) if fires else math.nan,
        "citizen_burning": float(kinds.get("burning", 0)) if cit else math.nan,
        "citizen_smoke": float(kinds.get("smoke", 0)) if cit else math.nan,
        "citizen_dust": float(kinds.get("dust", 0)) if cit else math.nan,
        "traffic_ratio": _num((traffic or {}).get("ratio")),
        "festival_fireworks": float(bool(fest and fest[1] == "fireworks")),
        "festival_bonfire": float(bool(fest and fest[1] == "bonfire")),
    }


# ---------- fusion
@dataclass
class Fusion:
    evidence: list[Evidence]
    scores: dict[str, float]
    probs: dict[str, float]
    evidence_for: dict[str, list[str]]
    evidence_against: dict[str, list[str]]
    kinds_for: dict[str, list[str]]
    missing: dict[str, list[str]]
    features: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"evidence": [e.model_dump(mode="json", exclude_none=True) for e in self.evidence],
                "scores": self.scores, "probs": self.probs, "evidence_for": self.evidence_for,
                "evidence_against": self.evidence_against, "kinds_for": self.kinds_for, "missing": self.missing,
                "features": {k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in self.features.items()}}


class _Builder:
    def __init__(self, ctx: dict):
        self.ctx = ctx
        self.items: list[Evidence] = []

    def add(self, name: str, kind: str, summary: str, supports=(), contradicts=(), strength="medium",
            value=None, unit=None, inputs=(), simulated=False, lat=None, lng=None):
        lineage = [i for i in inputs if i]
        prov_in = self.ctx["inputs"].get("origins") or []
        origin = "modelled"
        prov = {"origin": origin, "provider": PROVIDER, "is_simulated": bool(simulated),
                "generated_at": self.ctx["clock"], "observed_at": self.ctx["clock"], "resolution": "station",
                "uncertainty": {"kind": "strength", "level": strength},
                "lineage": lineage + [f"data:{o}" for o in prov_in][:4]}
        self.items.append(Evidence.model_validate({
            "id": f"ev_sig_{name}", "kind": kind, "summary": summary, "value": value, "unit": unit,
            "supports": list(supports), "contradicts": list(contradicts), "lat": lat, "lng": lng,
            "provenance": prov}))


def fuse(ctx: dict, extra: list[Evidence] | None = None) -> Fusion:
    """Run every signal over the context. `extra` = descriptive tool evidence that already carries supports
    (citizen reports); it is scored too but not duplicated."""
    b = _Builder(ctx)
    ins = ctx["inputs"]
    f = feature_vector(ctx)
    clock = parse_dt(ctx["clock"])
    readings_ev = ins.get("readings")
    coarse = (_ok(f["ratio_pm"]) and f["ratio_pm"] < 0.5) or (
        _ok(f["pm10_rise"]) and _ok(f["pm25_rise"]) and f["pm10_rise"] > 1.1 * f["pm25_rise"])

    # 1 PM2.5/PM10 ratio
    r = f["ratio_pm"]
    if _ok(r):
        if r > 0.6:
            b.add("ratio", "pollutant_ratio", f"PM2.5/PM10 ratio is {r:g}, typical of combustion rather than coarse dust.",
                  COMBUSTION, DUST, "high" if r >= 0.7 else "medium", r, "ratio", [readings_ev])
        elif r < 0.4:
            b.add("ratio", "pollutant_ratio", f"PM2.5/PM10 ratio is {r:g}, typical of coarse dust rather than combustion.",
                  DUST, COMBUSTION, "high" if r < 0.3 else "medium", r, "ratio", [readings_ev])
        else:
            b.add("ratio", "pollutant_ratio", f"PM2.5/PM10 ratio is {r:g}: a mix of fine and coarse particles.",
                  ["road_dust", "traffic"], [], "low", r, "ratio", [readings_ev])

    # 2 CO co-rise (combustion)
    co = f["co_rise"]
    if _ok(co) and co >= 1.3:
        b.add("co", "pollutant_ratio", f"CO rose {co:g} times its baseline together with PM2.5, which points to combustion.",
              COMBUSTION, [], "high" if co >= 1.8 else "medium", co, "x", [readings_ev])

    # 3 traffic chemistry + timing
    no2 = f["no2_rise"]
    rush = bool(f["rush_hour"])
    if _ok(no2) and _ok(co) and no2 >= 1.3 and co >= 1.2:
        b.add("traffic_gases", "pollutant_ratio",
              f"NO2 rose {no2:g} times and CO {co:g} times" + (" during the rush hour." if rush else " outside rush hours."),
              ["traffic"], [], "high" if rush else "medium", no2, "x", [readings_ev])
    elif _ok(no2) and no2 < 1.1 and _ok(f["pm25_rise"]) and f["pm25_rise"] >= 1.5:
        b.add("traffic_gases", "pollutant_ratio", f"NO2 stayed near its baseline ({no2:g} times) while PM2.5 rose.",
              [], ["traffic"], "low", no2, "x", [readings_ev])

    # 4 timing
    fest = festival_at(clock)
    h = ist_hour(clock)
    if fest and fest[1] == "fireworks":
        b.add("timing", "timing", f"The event falls in the {fest[0]} fireworks window (evening to 02:00 IST).",
              ["other"], ["construction_dust"], "high", round(h, 1), "h IST")
    elif fest and fest[1] == "bonfire":
        b.add("timing", "timing", f"The event falls in the {fest[0]} morning bonfire window (04:00–10:00 IST).",
              ["biomass_burning", "waste_burning"], ["traffic"], "high", round(h, 1), "h IST")
    elif rush:
        b.add("timing", "timing", f"The event is during the rush hour ({h:.0f}:00 IST).", ["traffic"], [], "low",
              round(h, 1), "h IST")
    elif h >= 22 or h < 5:
        b.add("timing", "timing", f"The event is at night ({h:.0f}:00 IST), when construction is usually idle.",
              ["household"], ["construction_dust"], "low", round(h, 1), "h IST")

    # 4a cooking hours: household fuel use peaks 05–09 and 18–22 IST; needs a combustion signature without a NO2 rise
    combustion = _ok(f["ratio_pm"]) and f["ratio_pm"] > 0.6 and _ok(co) and co >= 1.2
    if not fest and combustion and (5 <= h < 9 or 18 <= h < 22) and not (_ok(no2) and no2 >= 1.2):
        b.add("cooking_hours", "timing", f"A combustion rise at {h:.0f}:00 IST, in the morning/evening household "
              "cooking hours, without a NO2 rise.", ["household"], [], "low", round(h, 1), "h IST", [readings_ev])

    # 4b off-peak: a sharp rise outside rush hours argues (weakly) against traffic
    if not rush and _ok(f["pm25_rise"]) and f["pm25_rise"] >= 1.5:
        b.add("offpeak", "timing", f"PM2.5 rose {f['pm25_rise']:g} times outside the morning and evening rush hours "
              f"({h:.0f}:00 IST).", [], ["traffic"], "low", round(h, 1), "h IST", [readings_ev])

    # 5 simulated traffic load
    tr = ctx.get("traffic")
    if tr and _ok(tr.get("ratio")):
        if tr["ratio"] >= 1.2:
            b.add("traffic_load", "traffic", f"Simulated traffic load is {tr['ratio']:g} times the usual level.",
                  ["traffic"], [], "low", tr["ratio"], "x", [ins.get("traffic")], simulated=True)
        elif tr["ratio"] <= 0.8:
            b.add("traffic_load", "traffic", f"Simulated traffic load is low ({tr['ratio']:g} times usual).",
                  [], ["traffic"], "low", tr["ratio"], "x", [ins.get("traffic")], simulated=True)

    # 6 industry
    so2 = f["so2_rise"]
    ind = f["industrial_upwind"]
    # two independent observations: the chemistry (SO2) and the land use (industry upwind)
    if _ok(so2):
        if so2 >= 1.5:
            b.add("so2", "pollutant_ratio", f"SO2 rose {so2:g} times its baseline, a marker of fuel combustion in "
                  "industry.", ["industry"], [], "high" if so2 >= 2 else "medium", so2, "x", [readings_ev])
        elif so2 < 1.2:
            b.add("so2", "pollutant_ratio", f"SO2 stayed near its baseline ({so2:g} times).",
                  [], ["industry"], "medium" if _ok(ind) and ind >= 1 else "low", so2, "x", [readings_ev])
    if _ok(ind) and ind >= 1:
        b.add("industry_upwind", "land_use", f"{ind:g} industrial area(s) lie upwind within 3 km.",
              ["industry"] if not (_ok(so2) and so2 < 1.2) else [], [], "medium" if _ok(so2) and so2 >= 1.5 else "low",
              ind, "areas", [ins.get("features")])

    # 7 construction dust
    cons = _feature_items(ctx, "construction", 1.5)
    if ctx["features"]:
        if cons and coarse:
            b.add("construction", "land_use", f"{len(cons)} construction site(s) within 1.5 km upwind and coarse "
                  "particles dominate.", ["construction_dust"], [], "high", float(len(cons)), "sites",
                  [ins.get("features"), readings_ev], lat=cons[0]["lat"], lng=cons[0]["lng"])
        elif cons:
            b.add("construction", "land_use", f"{len(cons)} construction site(s) within 1.5 km upwind, but the "
                  "particles are mostly fine.", ["construction_dust"], [], "low", float(len(cons)), "sites",
                  [ins.get("features")], lat=cons[0]["lat"], lng=cons[0]["lng"])
        else:
            b.add("construction", "land_use", "No construction site within 1.5 km upwind.", [], ["construction_dust"],
                  "low", 0.0, "sites", [ins.get("features")])

    # 8 fires
    fi = ctx.get("fires")
    if fi is not None:
        if fi["upwind_count"] >= 1 and _ok(co) and co >= 1.2:
            b.add("fire", "fire", f"{fi['upwind_count']} satellite fire(s) upwind in 24 h with a CO rise.",
                  ["biomass_burning"], [], "high", float(fi["upwind_count"]), "fires", [ins.get("fires")])
        elif fi["count"] >= 1:
            b.add("fire", "fire", f"{fi['count']} satellite fire(s) nearby but not upwind or without a CO rise.",
                  ["biomass_burning"], [], "low", float(fi["count"]), "fires", [ins.get("fires")])
        else:
            b.add("fire", "fire", f"No satellite fire within {fi.get('radius_km', 25):g} km in 24 h.",
                  [], ["biomass_burning"], "medium", 0.0, "fires", [ins.get("fires")])

    # 9 regional transport
    rf, tkm, ws = f["regional_frac"], f["traj_km"], f["wind_speed"]
    local_traj = (ctx["trajectory"] or {}).get("local")
    # two independent observations: neighbouring stations rose too, and the air came from far away
    if _ok(rf) and rf >= 0.6:
        b.add("regional", "neighbour_station", f"{rf:.0%} of stations 5–15 km away also rose: the rise is "
              "widespread, not local.", ["regional_transport"], ["construction_dust"], "high", rf, "share",
              [ins.get("regional")])
    if local_traj is False and _ok(ws) and ws >= 1.5:
        b.add("trajectory_far", "trajectory", f"The back-trajectory reaches {tkm:g} km with {ws:g} m/s winds: the "
              "air mass came from outside the city area.", ["regional_transport"], [],
              "medium" if _ok(rf) and rf >= 0.6 else "low", tkm, "km", [ins.get("trajectory"), ins.get("wind")])
    if local_traj is True and _ok(ws) and ws < 1.5:
        b.add("regional", "trajectory", f"Calm wind ({ws:g} m/s) and a local back-trajectory ({tkm:g} km): the "
              "pollution built up locally.", [], ["regional_transport"], "high", tkm, "km",
              [ins.get("trajectory"), ins.get("wind")])
    if _ok(rf) and rf < 0.3:
        b.add("regional", "neighbour_station", f"Only {rf:.0%} of stations 5–15 km away rose: the rise is local.",
              [], ["regional_transport"], "medium", rf, "share", [ins.get("regional")])

    # 10 natural dust
    rh = f["rh"]
    if _ok(ws) and ws >= 5 and coarse and (not _ok(rh) or rh < 45):
        b.add("natural_dust", "wind", f"Strong dry wind ({ws:g} m/s) with coarse particles.",
              ["natural_dust"], [], "high", ws, "m/s", [ins.get("wind")])
    elif _ok(ws) and ws < 4:
        b.add("natural_dust", "wind", f"Wind is too weak ({ws:g} m/s) to lift natural dust.", [], ["natural_dust"],
              "medium" if ws < 1.5 else "low", ws, "m/s", [ins.get("wind")])

    # 11 road dust: major roads ≤ 1 km + coarse particles
    roads = f["roads_major"]
    if _ok(roads) and roads >= 1 and coarse:
        b.add("road_dust", "land_use", f"{roads:g} major road(s) within 1 km and coarse particles dominate.",
              ["road_dust"], [], "medium", roads, "roads", [ins.get("features"), readings_ev])

    items = b.items + [e for e in (extra or []) if e.supports or e.contradicts]
    return _score(items, ctx, f)


def _score(items: list[Evidence], ctx: dict, f: dict) -> Fusion:
    scores = {c: 0.0 for c in SOURCE_CATEGORIES}
    efor = {c: [] for c in SOURCE_CATEGORIES}
    eagainst = {c: [] for c in SOURCE_CATEGORIES}
    kinds = {c: set() for c in SOURCE_CATEGORIES}
    for e in items:
        level = (e.provenance.uncertainty.level if e.provenance.uncertainty else None) or "medium"
        w = WEIGHT[level]
        for c in e.supports:
            scores[c] += w
            efor[c].append(e.id)
            kinds[c].add(e.kind)
        for c in e.contradicts:
            scores[c] -= CONTRA * w
            eagainst[c].append(e.id)
    z = max(scores.values())
    ex = {c: math.exp((s - z) / TEMPERATURE) for c, s in scores.items()}
    tot = sum(ex.values())
    probs = {c: round(v / tot, 4) for c, v in ex.items()}
    return Fusion(evidence=items, scores={c: round(s, 3) for c, s in scores.items()}, probs=probs,
                  evidence_for=efor, evidence_against=eagainst, kinds_for={c: sorted(k) for c, k in kinds.items()},
                  missing=missing_evidence(ctx, f), features=f)


def missing_evidence(ctx: dict, f: dict) -> dict[str, list[str]]:
    m = {c: [] for c in SOURCE_CATEGORIES}
    tr = ctx.get("traffic")
    if not tr or tr.get("simulated", True):
        m["traffic"].append("Measured traffic counts (traffic load here is simulated)")
    if not _ok(f["no2_rise"]):
        m["traffic"].append("NO2 at a nearby station")
    if not _ok(f["so2_rise"]):
        m["industry"].append("SO2 at a nearby station")
    m["industry"].append("Stack emission or inspection records")
    if not _ok(f["pm10_rise"]):
        m["construction_dust"].append("PM10 at a nearby station")
    m["construction_dust"].append("Site inspection or a citizen photo of the site")
    if not _ok(f["citizen_burning"]) or f["citizen_burning"] == 0:
        m["waste_burning"].append("Citizen photos of open burning")
    if ctx.get("fires") is None:
        m["biomass_burning"].append("Satellite fire detections (NASA FIRMS)")
    m["biomass_burning"].append("Chemical speciation (levoglucosan, potassium)")
    m["regional_transport"].append("Aerosol optical depth (AOD) field")
    if not _ok(f["regional_frac"]):
        m["regional_transport"].append("Stations 5–15 km away")
    m["natural_dust"].append("CAMS dust field")
    m["road_dust"].append("Road silt-loading survey")
    m["household"].append("Household fuel-use survey for the ward")
    m["other"].append("Chemical speciation (potassium, metals) to identify firework or other smoke")
    m["waste_burning"].append("Field check of the reported burning spot")
    for c, items in m.items():
        if not items:
            items.append("A second independent measurement (e.g. a mobile monitoring run)")
    return m
