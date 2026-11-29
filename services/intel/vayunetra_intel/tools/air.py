"""Air-quality tools: readings, NAQI, station health, forecast, episode risk, hotspots (all via ports)."""
from __future__ import annotations

from .. import ports
from ..engines import readings as R
from ..engines.geo import haversine_km
from .base import ToolOutput, data_origin, evidence, tool


@tool("get_readings", "Readings of all pollutants from stations within radius_km of a point over the last hours, "
                      "with per-pollutant latest, baseline and rise.")
def get_readings(lat: float, lng: float, radius_km: float = 5.0, hours: int = 24) -> ToolOutput:
    """Event signature first: per pollutant, stats come from the stations that rose (PM2.5 or PM10 ≥ 1.5×) when they
    report it, else from all measuring stations, else from modelled grid cells (CAMS, ~45 km) as a last resort."""
    rows = ports.readings_near(lat, lng, radius_km, hours)
    measured = [r for r in rows if r.provenance.origin != "modelled"] or rows
    by = R.series_by_station(measured)

    def rise(st, p):
        return R.station_stats(st[p])["rise"] if p in st else None

    station_rise = {sid: rise(st, "pm25") for sid, st in by.items() if "pm25" in st}
    rose = sorted(sid for sid, st in by.items() if max(rise(st, "pm25") or 0, rise(st, "pm10") or 0) >= R.RISE)
    layers = [[r for r in measured if r.station_id in rose], measured, rows]
    summary: dict = {}
    for p in sorted({r.pollutant for r in rows}):
        for layer in layers:
            sub = [r for r in layer if r.pollutant == p]
            if sub:
                summary[p] = R.pollutant_summary(sub)[p]
                break
    ratio = R.pm_ratio(layers[0]) if rose else None
    ratio = ratio if ratio is not None else R.pm_ratio(measured)
    stations = sorted({r.station_id for r in rows})
    simulated = sorted({r.station_id for r in rows if r.provenance.is_simulated})
    return ToolOutput({"lat": lat, "lng": lng, "radius_km": radius_km, "hours": hours, "stations": stations,
                       "count": len(rows), "pollutants": summary, "pm25_pm10_ratio": ratio,
                       "station_rise": station_rise, "stations_rose": rose, "simulated_stations": simulated,
                       "modelled_cells_excluded": len({r.station_id for r in rows}) - len(by) if measured is not rows else 0,
                       "providers": sorted({r.provenance.provider for r in rows}),
                       "origins": sorted({r.provenance.origin for r in rows}), "_readings": rows})


@tool("get_naqi", "Current Indian NAQI for a ward (value, band, dominant pollutant, sub-indices).")
def get_naqi(ward_id: str) -> ToolOutput:
    n = ports.naqi_now(ward_id)
    return ToolOutput({"ward_id": ward_id, "naqi": n.model_dump(mode="json", exclude_none=True),
                       "summary": f"NAQI {n.value:g} ({n.band.replace('_', ' ')}), dominant {n.dominant}"})


@tool("get_station_health", "Health of stations near an event (flatline, stale, offline) and whether healthy "
                            "neighbours confirm the rise (real event vs sensor fault).")
def get_station_health(lat: float, lng: float, station_ids: list[str], radius_km: float = 5.0,
                       hours: int = 24, pollutant: str = "pm25") -> ToolOutput:
    clock = ports.replay_clock()
    rows = [r for r in ports.readings_near(lat, lng, radius_km, hours) if r.pollutant == pollutant]
    by = R.series_by_station(rows)
    simulated = {r.station_id: r.provenance.is_simulated for r in rows}
    stations = {}
    for sid in sorted(set(by) | set(station_ids)):
        pts = by.get(sid, {}).get(pollutant, [])
        h, reasons = R.health(pts, clock, pollutant)
        st = R.station_stats(pts)
        stations[sid] = {"health": h, "reasons": reasons, "rise": st["rise"], "latest": st["latest"],
                         "baseline": st["baseline"], "reference": not simulated.get(sid, True),
                         "event_station": sid in station_ids}
    healthy_rose = [s for s, v in stations.items() if v["health"] == "ok" and (v["rise"] or 0) >= R.RISE]
    own_ok = [s for s in station_ids if stations.get(s, {}).get("health") == "ok"
              and (stations[s]["rise"] or 0) >= R.RISE]
    ref_rose = [s for s in healthy_rose if stations[s]["reference"]]
    real = bool(own_ok) and (len(healthy_rose) >= 2 or bool(ref_rose))
    faulty = [s for s in station_ids if stations.get(s, {}).get("health") != "ok"]
    if real:
        reason = None
    elif faulty and not own_ok:
        reason = "event station(s) " + ", ".join(f"{s} ({stations[s]['health']})" for s in faulty) + \
                 " are faulty and no healthy event station confirms the rise"
    else:
        reason = "fewer than two healthy stations (or no reference station) confirm the rise"
    ev = []
    if healthy_rose or ref_rose:
        best = max(ref_rose or healthy_rose, key=lambda s: stations[s]["rise"] or 0)
        b = stations[best]
        kind = "reference" if b["reference"] else "low-cost"
        prov = data_origin([r.provenance for r in rows if r.station_id in healthy_rose], "openaq")
        ev.append(evidence(
            "ev_neighbour", "neighbour_station",
            f"{len(healthy_rose)} healthy station(s) rose at least {R.RISE} times their baseline; the {kind} station "
            f"{best} rose {b['rise']} times, so the spike is {'not a sensor fault' if real else 'not confirmed'}.",
            prov, value=b["rise"], unit="x", strength="high" if real and ref_rose else "medium"))
    return ToolOutput({"stations": stations, "real_event": real, "healthy_rose": healthy_rose,
                       "reference_rose": ref_rose, "dismiss_reason": reason}, ev)


@tool("forecast", "PM2.5/PM10/NAQI forecast with p10–p90 interval for a ward or station.")
def forecast(kind: str, id: str, pollutant: str = "pm25") -> ToolOutput:
    f = ports.forecast(kind, id, pollutant)
    peak = max(f.points, key=lambda p: p.p50) if f.points else None
    return ToolOutput({"forecast": f.model_dump(mode="json", exclude_none=True), "points": len(f.points),
                       "peak_p50": peak.p50 if peak else None, "peak_at": peak.valid_at if peak else None,
                       "summary": f"{pollutant.upper()} forecast peak {peak.p50:g} (p10 {peak.p10:g}–p90 {peak.p90:g}) "
                                  f"at {peak.valid_at}" if peak else "no forecast points"})


@tool("episode_risk", "Probability that NAQI exceeds the episode threshold in the next 24 h for a ward.")
def episode_risk(ward_id: str) -> ToolOutput:
    e = ports.episode(ward_id)
    if e is None:
        return ToolOutput({"ward_id": ward_id, "episode": None, "summary": "no episode expected"})
    return ToolOutput({"ward_id": ward_id, "episode": e.model_dump(mode="json", exclude_none=True),
                       "probability": e.probability, "graded_stage": e.graded_stage,
                       "summary": f"episode probability {e.probability:g} above NAQI {e.threshold:g}"
                                  + (f", graded stage {e.graded_stage}" if e.graded_stage else "")})


@tool("find_hotspots", "Current hotspots; with a point, the nearest one and its distance.")
def find_hotspots(lat: float | None = None, lng: float | None = None) -> ToolOutput:
    hs = ports.hotspots()
    data = {"hotspots": [h.id for h in hs], "count": len(hs)}
    if lat is not None and lng is not None and hs:
        # contract centroid is [lng, lat] (GeoJSON order)
        near = min(hs, key=lambda h: haversine_km(lat, lng, h.centroid[1], h.centroid[0]))
        data.update(nearest=near.id, nearest_km=round(haversine_km(lat, lng, near.centroid[1], near.centroid[0]), 2),
                    nearest_severity=near.severity, nearest_peak_pm25=near.peak_pm25)
    data["summary"] = f"{len(hs)} hotspot(s)" + (f"; nearest {data['nearest']} at {data['nearest_km']} km"
                                                 if "nearest" in data else "")
    return ToolOutput(data)
