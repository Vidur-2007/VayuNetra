"""Weather tools: current weather, wind history, back-trajectory (simple hourly advection)."""
from __future__ import annotations

from .. import ports
from ..engines.geo import haversine_km, move, sector, vector_mean_dir
from .base import ToolOutput, data_origin, evidence, tool

CALM_MS = 1.0
LOW_BLH_M = 300
LOCAL_KM = 20.0          # a back-trajectory that stays inside the metro area = local air mass


@tool("get_weather", "Weather at the event place and replay time: temperature, humidity, wind, boundary layer.")
def get_weather(lat: float, lng: float) -> ToolOutput:
    w = ports.weather_at(lat, lng, ports.replay_clock())
    return ToolOutput({"weather": w.model_dump(mode="json", exclude_none=True), "wind_speed_ms": w.wind_speed_ms,
                       "wind_dir_deg": w.wind_dir_deg, "blh_m": w.blh_m, "rh": w.rh,
                       "summary": f"wind {w.wind_speed_ms:g} m/s from {sector(w.wind_dir_deg)}, "
                                  f"boundary layer {w.blh_m:g} m" if w.blh_m is not None else
                                  f"wind {w.wind_speed_ms:g} m/s from {sector(w.wind_dir_deg)}"})


def wind_summary(hist) -> dict:
    if not hist:
        return {"hours": 0, "mean_speed_ms": None, "mean_dir_deg": None, "calm_hours": 0, "min_blh_m": None}
    speeds = [w.wind_speed_ms for w in hist]
    dirs = [w.wind_dir_deg for w in hist]
    blh = [w.blh_m for w in hist if w.blh_m is not None]
    d = vector_mean_dir(dirs, speeds)
    return {"hours": len(hist), "mean_speed_ms": round(sum(speeds) / len(speeds), 2),
            "mean_dir_deg": round(d, 1) if d is not None else None, "calm_hours": sum(s < CALM_MS for s in speeds),
            "min_blh_m": min(blh) if blh else None, "rh": hist[-1].rh}


@tool("get_wind", "Hourly wind history (speed, direction, boundary layer) for the last hours, with calm hours.")
def get_wind(lat: float, lng: float, hours: int = 6) -> ToolOutput:
    hist = ports.wind_history(lat, lng, hours)
    s = wind_summary(hist)
    ev = []
    if s["hours"]:
        calm = s["calm_hours"] >= max(1, s["hours"] // 2)
        trapped = s["min_blh_m"] is not None and s["min_blh_m"] < LOW_BLH_M
        text = (f"Mean wind {s['mean_speed_ms']} m/s from {sector(s['mean_dir_deg'])} over {s['hours']} h, "
                f"{s['calm_hours']} calm hour(s)")
        if s["min_blh_m"] is not None:
            text += f"; boundary layer down to {s['min_blh_m']:g} m"
        text += ": pollution is trapped locally." if calm and trapped else "."
        ev.append(evidence("ev_wind", "wind", text, data_origin([w.provenance for w in hist], "open-meteo-weather",
                                                                   "grid-11km"),
                           value=s["mean_speed_ms"], unit="m/s"))
    return ToolOutput({**s, "series": [{"wind_speed_ms": w.wind_speed_ms, "wind_dir_deg": w.wind_dir_deg,
                                        "blh_m": w.blh_m} for w in hist], "_history": hist}, ev)


def trajectory(lat: float, lng: float, hist) -> dict:
    """Backward advection: each hour, step upwind (towards wind-from) by speed × 1 h."""
    path = [[round(lat, 5), round(lng, 5)]]
    cur = (lat, lng)
    for w in reversed(hist):
        cur = move(cur[0], cur[1], w.wind_dir_deg, w.wind_speed_ms * 3.6)
        path.append([round(cur[0], 5), round(cur[1], 5)])
    dist = [haversine_km(lat, lng, p[0], p[1]) for p in path]
    return {"path": path, "max_distance_km": round(max(dist), 2), "end_distance_km": round(dist[-1], 2),
            "hours": len(hist)}


@tool("back_trajectory", "Simple 6–12 h back-trajectory from hourly winds: where the air came from and how far.")
def back_trajectory(lat: float, lng: float, hours: int = 6) -> ToolOutput:
    hours = max(1, min(12, hours))
    hist = ports.wind_history(lat, lng, hours)
    t = trajectory(lat, lng, hist)
    from ..engines.geo import bearing_deg
    end = t["path"][-1]
    t["origin_bearing_deg"] = round(bearing_deg(lat, lng, end[0], end[1]), 1) if t["end_distance_km"] > 0.01 else None
    local = t["max_distance_km"] <= LOCAL_KM
    where = sector(t["origin_bearing_deg"]) if t["origin_bearing_deg"] is not None else "the same place"
    text = (f"The {t['hours']} h back-trajectory stays within {t['max_distance_km']} km and starts to the {where}: "
            + ("the air mass is local." if local else "air arrived from outside the city area."))
    ev = [evidence("ev_trajectory", "trajectory", text,
                   {**data_origin([w.provenance for w in hist], "open-meteo-weather", "grid-11km"),
                    "origin": "modelled", "provider": "vayunetra-trajectory@v1"},
                   value=t["max_distance_km"], unit="km", lat=end[0], lng=end[1])]
    return ToolOutput({**t, "local": local}, ev)
