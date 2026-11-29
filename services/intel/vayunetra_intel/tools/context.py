"""Context tools: nearby land use (OSM), satellite fires, simulated traffic load, citizen reports."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from .. import ports
from ..engines.geo import bearing_deg, haversine_km, is_rush_hour, ist_hour, is_upwind, sector, utc
from ..ports import _geom_point, parse_dt
from .base import ToolOutput, data_origin, evidence, iso, now_iso, tool

KIND_LABEL = {"roads_major": "major road", "construction": "construction site", "industrial": "industrial area",
              "school": "school", "hospital": "hospital"}


@tool("nearby_features", "OSM features (roads_major, construction, industrial, school, hospital) within radius_km, "
                         "with distance, bearing and whether each is upwind.")
def nearby_features(lat: float, lng: float, radius_km: float = 2.0, kinds: list[str] | None = None,
                    wind_from_deg: float | None = None) -> ToolOutput:
    kinds = kinds or ["roads_major", "construction", "industrial"]
    fc = ports.features_near(lat, lng, radius_km, kinds)
    items = []
    for f in fc.features:
        props = f.properties or {}
        p = _geom_point(f.geometry)
        if p is None:
            continue
        b = bearing_deg(lat, lng, p[0], p[1])
        items.append({"kind": props.get("kind"), "distance_km": round(haversine_km(lat, lng, p[0], p[1]), 2),
                      "bearing_deg": round(b, 1), "sector": sector(b), "upwind": is_upwind(b, wind_from_deg),
                      "lat": round(p[0], 5), "lng": round(p[1], 5)})
    counts = {k: sum(1 for i in items if i["kind"] == k) for k in kinds}
    upwind = {k: sum(1 for i in items if i["kind"] == k and i["upwind"]) for k in kinds}
    prov = data_origin([], "osm")
    prov.update(origin="observed" if prov["origin"] != "replay" else "replay", resolution="ward")
    ev = []
    for k in kinds:
        if k not in ("construction", "industrial", "roads_major") or not counts[k]:
            continue
        near = min((i for i in items if i["kind"] == k), key=lambda i: i["distance_km"])
        label = KIND_LABEL.get(k, k)
        text = (f"{counts[k]} {label}(s) within {radius_km:g} km, nearest {near['distance_km']} km to the "
                f"{near['sector']}" + (f"; {upwind[k]} upwind." if wind_from_deg is not None else "."))
        ev.append(evidence(f"ev_landuse_{k}", "land_use", text, prov, value=float(counts[k]), unit="features",
                           lat=near["lat"], lng=near["lng"]))
    return ToolOutput({"counts": counts, "upwind": upwind, "features": items, "radius_km": radius_km,
                       "wind_from_deg": wind_from_deg}, ev)


@tool("get_fires", "NASA FIRMS active fires within radius_km in the last hours, with distance and upwind flag.")
def get_fires(lat: float, lng: float, radius_km: float = 25.0, hours: int = 24,
              wind_from_deg: float | None = None) -> ToolOutput:
    fires = ports.fires_near(lat, lng, radius_km, hours)
    items = []
    for f in fires:
        b = bearing_deg(lat, lng, f.lat, f.lng)
        items.append({"id": f.id, "distance_km": round(haversine_km(lat, lng, f.lat, f.lng), 2), "sector": sector(b),
                      "upwind": is_upwind(b, wind_from_deg), "frp": f.frp, "detected_at": f.detected_at})
    up = [i for i in items if i["upwind"]]
    prov = data_origin([f.provenance for f in fires], "nasa-firms", "grid-1km")
    if not items:
        text = f"NASA FIRMS shows no active fire within {radius_km:g} km in the last {hours} h."
    else:
        near = min(items, key=lambda i: i["distance_km"])
        text = (f"NASA FIRMS shows {len(items)} active fire(s) within {radius_km:g} km in {hours} h, nearest "
                f"{near['distance_km']} km to the {near['sector']}; {len(up)} upwind.")
    return ToolOutput({"count": len(items), "upwind_count": len(up), "fires": items, "radius_km": radius_km,
                       "hours": hours},
                      [evidence("ev_fire", "fire", text, prov, value=float(len(items)), unit="fires")])


# ---------- simulated traffic (no free live traffic feed): deterministic, always labelled simulated
_PROFILE = [0.25, 0.2, 0.18, 0.18, 0.25, 0.45, 0.75, 1.1, 1.45, 1.4, 1.15, 1.0, 1.0, 1.0, 1.0, 1.05, 1.2, 1.45,
            1.6, 1.55, 1.3, 1.0, 0.7, 0.4]


def traffic_index(lat: float, lng: float, at: datetime) -> float:
    h = int(ist_hour(at)) % 24
    weekday = at.weekday() < 5
    seed = int(hashlib.sha256(f"{lat:.3f},{lng:.3f},{at:%Y%m%d%H}".encode()).hexdigest()[:6], 16) / 0xFFFFFF
    return round(_PROFILE[h] * (1.0 if weekday else 0.85) * (0.92 + 0.16 * seed), 2)


@tool("traffic_load", "Simulated traffic load near a point at the replay time relative to the usual level for that "
                      "hour (no free live traffic feed exists; always labelled simulated).")
def traffic_load(lat: float, lng: float, roads_major: int | None = None) -> ToolOutput:
    clock = ports.replay_clock()
    idx = traffic_index(lat, lng, clock)
    usual = _PROFILE[int(ist_hour(clock)) % 24]
    ratio = round(idx / usual, 2) if usual else 1.0
    rush = is_rush_hour(clock)
    prov = {"origin": "simulated", "provider": "traffic-sim", "is_simulated": True, "generated_at": now_iso(),
            "observed_at": iso(clock), "resolution": "ward", "averaging_period": "1h",
            "lineage": ["traffic-sim@v1 (hour-of-day profile)"]}
    text = (f"Simulated traffic load is {ratio:g} times the usual level for this hour"
            + (" during the evening/morning rush hour." if rush else ".")
            + (f" {roads_major} major road(s) nearby." if roads_major else ""))
    return ToolOutput({"ratio": ratio, "index": idx, "rush_hour": rush, "simulated": True, "roads_major": roads_major},
                      [evidence("ev_traffic", "traffic", text, prov, value=ratio, unit="x", lat=lat, lng=lng)])


REPORT_SUPPORTS = {"burning": ["waste_burning", "biomass_burning"], "smoke": ["waste_burning", "other"],
                   "dust": ["construction_dust", "road_dust"], "other": []}


@tool("citizen_reports_near", "Citizen pollution reports within radius_km in the last hours (of the replay time or now).")
def citizen_reports_near(lat: float, lng: float, radius_km: float = 2.0, hours: int = 2) -> ToolOutput:
    from ..store import store
    clock = ports.replay_clock()
    now = datetime.now(timezone.utc)
    rows = []
    for r in list(store.reports.values()):
        t = utc(parse_dt(r["created_at"]))
        age = min(abs((clock - t).total_seconds()), abs((now - t).total_seconds())) / 3600
        d = haversine_km(lat, lng, r["lat"], r["lng"])
        if d <= radius_km and age <= hours and r.get("status") != "duplicate":
            rows.append({"id": r["id"], "kind": r["kind"], "distance_km": round(d, 2), "created_at": r["created_at"],
                         "vision": (r.get("vision") or {}).get("label")})
    kinds = {k: sum(1 for x in rows if x["kind"] == k) for k in REPORT_SUPPORTS}
    ev = []
    if rows:
        supports = sorted({s for x in rows for s in REPORT_SUPPORTS[x["kind"]]})
        desc = ", ".join(f"{n} {k}" for k, n in kinds.items() if n)
        ev.append(evidence("ev_citizen", "citizen_report",
                           f"{len(rows)} citizen report(s) within {radius_km:g} km in the last {hours} h ({desc}).",
                           {"origin": "observed", "provider": "citizen-reports", "is_simulated": False,
                            "generated_at": now_iso(), "resolution": "station",
                            "lineage": [x["id"] for x in rows][:8]},
                           value=float(len(rows)), unit="reports", supports=supports,
                           strength="medium" if len(rows) >= 3 else "low", lat=lat, lng=lng))
    return ToolOutput({"count": len(rows), "kinds": kinds, "reports": rows}, ev)
