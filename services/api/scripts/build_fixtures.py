"""Build data/fixtures/*.json: contract-exact stub data for every Part A endpoint (P0, DATA_MODE=fixtures).

Deterministic (seeded). Every value carries full provenance with lineage ["fixture:<file>"], so fixture values can
never pass as real data. Numbers are plausible for Hyderabad in late November but are NOT measurements.
NAQI values come from the real engine (vayunetra_api.engines.naqi) so bands and sub-indices are consistent.

Run from services/api:  .venv/Scripts/python scripts/build_fixtures.py   (or python on PATH with requirements)
"""
from __future__ import annotations

import json
import math
import random
import statistics
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pydantic import TypeAdapter  # noqa: E402

from vayunetra_api import fixtures as fx  # noqa: E402
from vayunetra_api.core.clock import iso  # noqa: E402
from vayunetra_api.core.config import FIXTURES_DIR  # noqa: E402
from vayunetra_api.engines import naqi as naqi_engine  # noqa: E402
from vayunetra_api.geo import haversine_km  # noqa: E402

GENERATOR = "build_fixtures@1"
CLOCK = datetime(2026, 11, 28, 6, 30, tzinfo=timezone.utc)  # 12:00 IST
NOW = iso(CLOCK)
rng = random.Random(20261128)

WARD_BBOX = (78.29, 17.30, 78.60, 17.56)  # lng_min, lat_min, lng_max, lat_max
GRID_BBOX = (78.25, 17.28, 78.65, 17.58)

# 30 Hyderabad localities used as demo wards until A1 brings the GHMC ward boundaries (id, name, zone, lat, lng)
LOCALITIES = [
    ("W-SLP-01", "Gachibowli", "Serilingampally", 17.4401, 78.3489), ("W-SLP-02", "Kondapur", "Serilingampally", 17.4699, 78.3578),
    ("W-SLP-03", "Madhapur", "Serilingampally", 17.4483, 78.3915), ("W-SLP-04", "Miyapur", "Serilingampally", 17.4968, 78.3614),
    ("W-SLP-05", "Lingampally", "Serilingampally", 17.4925, 78.3170), ("W-KKP-01", "Kukatpally", "Kukatpally", 17.4849, 78.4138),
    ("W-KKP-02", "KPHB Colony", "Kukatpally", 17.4935, 78.3990), ("W-KKP-03", "Moosapet", "Kukatpally", 17.4636, 78.4258),
    ("W-KKP-04", "Kompally", "Kukatpally", 17.5360, 78.4870), ("W-KHB-01", "Jubilee Hills", "Khairatabad", 17.4325, 78.4071),
    ("W-KHB-02", "Banjara Hills", "Khairatabad", 17.4156, 78.4347), ("W-KHB-03", "Ameerpet", "Khairatabad", 17.4375, 78.4482),
    ("W-KHB-04", "Mehdipatnam", "Khairatabad", 17.3959, 78.4312), ("W-KHB-05", "Tolichowki", "Khairatabad", 17.3986, 78.4140),
    ("W-KHB-06", "Nampally", "Khairatabad", 17.3890, 78.4680), ("W-SEC-01", "Secunderabad", "Secunderabad", 17.4399, 78.4983),
    ("W-SEC-02", "Begumpet", "Secunderabad", 17.4447, 78.4664), ("W-SEC-03", "Tarnaka", "Secunderabad", 17.4281, 78.5390),
    ("W-SEC-04", "Malkajgiri", "Secunderabad", 17.4530, 78.5280), ("W-SEC-05", "Alwal", "Secunderabad", 17.5030, 78.5090),
    ("W-CHR-01", "Charminar", "Charminar", 17.3616, 78.4747), ("W-CHR-02", "Falaknuma", "Charminar", 17.3313, 78.4730),
    ("W-CHR-03", "Malakpet", "Charminar", 17.3730, 78.5000), ("W-CHR-04", "Attapur", "Charminar", 17.3724, 78.4307),
    ("W-CHR-05", "Abids", "Charminar", 17.3920, 78.4760), ("W-CHR-06", "Himayatnagar", "Charminar", 17.4010, 78.4870),
    ("W-LBN-01", "LB Nagar", "LB Nagar", 17.3457, 78.5522), ("W-LBN-02", "Dilsukhnagar", "LB Nagar", 17.3688, 78.5247),
    ("W-LBN-03", "Saroornagar", "LB Nagar", 17.3530, 78.5320), ("W-LBN-04", "Uppal", "LB Nagar", 17.4058, 78.5591),
]

# Reference stations (CPCB/TSPCB CAAQMS names as listed on OpenAQ; coordinates approximate) + 2 simulated low-cost sensors.
# base = typical 24 h means (ug/m3; CO mg/m3) used to shape the fixture series.
STATIONS = [
    ("st-zoo-park", "Zoo Park, Hyderabad - TSPCB", 17.3497, 78.4510, dict(pm25=58, pm10=112, no2=31, so2=11, co=0.9, o3=38, nh3=18)),
    ("st-sanathnagar", "Sanathnagar, Hyderabad - TSPCB", 17.4559, 78.4332, dict(pm25=64, pm10=124, no2=38, so2=16, co=1.1, o3=34, nh3=21)),
    ("st-bollaram", "Bollaram Industrial Area, Hyderabad - TSPCB", 17.5402, 78.3577, dict(pm25=55, pm10=118, no2=27, so2=19, co=0.8, o3=41, nh3=16)),
    ("st-icrisat", "ICRISAT Patancheru, Hyderabad - TSPCB", 17.5184, 78.2788, dict(pm25=47, pm10=96, no2=22, so2=14, co=0.7, o3=44, nh3=15)),
    ("st-central-university", "Central University, Hyderabad - TSPCB", 17.4600, 78.3341, dict(pm25=42, pm10=88, no2=20, so2=9, co=0.6, o3=47, nh3=12)),
    ("st-somajiguda", "Somajiguda, Hyderabad - TSPCB", 17.4173, 78.4573, dict(pm25=61, pm10=118, no2=41, so2=10, co=1.2, o3=33, nh3=19)),
    ("st-kokapet", "Kokapet, Hyderabad - TSPCB", 17.3937, 78.3369, dict(pm25=44, pm10=102, no2=21, so2=8, co=0.6, o3=45, nh3=13)),
    ("st-ramachandrapuram", "Ramachandrapuram, Hyderabad - TSPCB", 17.5281, 78.2865, dict(pm25=51, pm10=105, no2=25, so2=15, co=0.8, o3=42, nh3=15)),
    ("st-kompally", "Kompally Municipal Office, Hyderabad - TSPCB", 17.5449, 78.4859, dict(pm25=53, pm10=109, no2=28, so2=10, co=0.9, o3=39, nh3=17)),
    ("st-nacharam", "Nacharam TSIIC IALA, Hyderabad - TSPCB", 17.4291, 78.5594, dict(pm25=57, pm10=115, no2=33, so2=17, co=1.0, o3=37, nh3=20)),
    ("st-new-malakpet", "New Malakpet, Hyderabad - TSPCB", 17.3730, 78.5098, dict(pm25=60, pm10=117, no2=36, so2=11, co=1.1, o3=35, nh3=19)),
]
SIMULATED = [  # low-cost PM sensors: PM only, so their NAQI is insufficient by design
    ("sim-01", "Low-cost sensor 01 (simulated)", 17.4870, 78.4105, dict(pm25=66, pm10=121), "ok"),
    ("sim-02", "Low-cost sensor 02 (simulated)", 17.4390, 78.4470, dict(pm25=48, pm10=97), "flatline"),
]
SPIKE_STATION = "st-sanathnagar"
SPIKE = {3: 121.0, 2: 182.0, 1: 166.0, 0: 149.0}  # hours before CLOCK -> PM2.5 1 h mean


def r(x: float, n: int = 1) -> float:
    return round(x, n)


def prov(file: str, origin: str, provider: str, resolution: str, *, observed_at: str | None = None,
         averaging: str | None = None, quality: float | None = None, unc: dict | None = None,
         simulated: bool = False) -> dict:
    p = {"origin": origin, "provider": provider, "is_simulated": simulated, "generated_at": NOW,
         "resolution": resolution, "lineage": [f"fixture:{file}"]}
    if observed_at:
        p["observed_at"] = observed_at
    if averaging:
        p["averaging_period"] = averaging
    if quality is not None:
        p["quality_score"] = quality
    if unc:
        p["uncertainty"] = unc
    return p


# ------------------------------------------------------------------ wards (Voronoi cells, clipped to the bbox)

def _clip(poly: list[tuple[float, float]], a: float, b: float, c: float) -> list[tuple[float, float]]:
    """Sutherland-Hodgman: keep the part of `poly` where a*x + b*y <= c."""
    out = []
    for i, p in enumerate(poly):
        q = poly[(i + 1) % len(poly)]
        fp, fq = a * p[0] + b * p[1] - c, a * q[0] + b * q[1] - c
        if fp <= 0:
            out.append(p)
        if (fp <= 0) != (fq <= 0):
            t = fp / (fp - fq)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def voronoi_cell(i: int) -> list[list[float]]:
    x0, y0, x1, y1 = WARD_BBOX
    poly = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    xi, yi = LOCALITIES[i][4], LOCALITIES[i][3]
    for j, loc in enumerate(LOCALITIES):
        if j != i:
            xj, yj = loc[4], loc[3]
            poly = _clip(poly, 2 * (xj - xi), 2 * (yj - yi), xj ** 2 + yj ** 2 - xi ** 2 - yi ** 2)
    ring = [[round(x, 5), round(y, 5)] for x, y in poly]
    return ring + [ring[0]]


def build_wards() -> dict:
    feats = []
    for i, (wid, name, _zone, lat, lng) in enumerate(LOCALITIES):
        feats.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [voronoi_cell(i)]},
                      "properties": {"id": wid, "name": name, "centroid": [lng, lat]}})
    return {"type": "FeatureCollection", "features": feats}


def nearest_ward(lat: float, lng: float) -> str:
    return min(LOCALITIES, key=lambda w: haversine_km(lat, lng, w[3], w[4]))[0]


# ------------------------------------------------------------------ series and NAQI

def diurnal(hour_utc: int) -> float:
    """Night/early-morning peak (shallow boundary layer) and a smaller evening-rush bump, IST."""
    h = (hour_utc + 5.5) % 24
    return 1 + 0.32 * math.cos(2 * math.pi * (h - 2) / 24) + 0.12 * math.exp(-((h - 20) ** 2) / 4)


def build_series() -> dict:
    out: dict[str, dict] = {}
    all_stations = [(sid, b, False, "ok") for sid, _n, _la, _ln, b in STATIONS] + \
                   [(sid, b, True, h) for sid, _n, _la, _ln, b, h in SIMULATED]
    for sid, base, simulated, health in all_stations:
        out[sid] = {}
        for pol in ("pm25", "pm10"):
            readings = []
            flat_value = None
            for k in range(47, -1, -1):  # 48 hourly values ending at CLOCK
                t = CLOCK - timedelta(hours=k)
                v = base[pol] * diurnal(t.hour) * (1 + rng.gauss(0, 0.07))
                if sid == SPIKE_STATION and k in SPIKE:
                    v = SPIKE[k] if pol == "pm25" else SPIKE[k] * 1.55
                if health == "flatline" and k <= 9:
                    flat_value = flat_value or r(v)
                    v = flat_value
                readings.append({
                    "station_id": sid, "pollutant": pol, "value": r(v), "unit": "ug/m3",
                    "provenance": prov("series.json", "simulated" if simulated else "observed",
                                       "sensor-sim" if simulated else "openaq", "station", observed_at=iso(t),
                                       averaging="1h", quality=(0.55 if simulated else 0.92), simulated=simulated)})
            out[sid][pol] = readings
    return out


def mean24(series: dict, sid: str, pol: str) -> float:
    return statistics.fmean(x["value"] for x in series[sid][pol][-24:])


def station_conc(series: dict) -> dict[str, dict[str, float]]:
    """24 h (PM, NO2, SO2, NH3) / 8 h (CO, O3) concentrations per station for NAQI."""
    conc = {}
    for sid, _n, _la, _ln, base in STATIONS:
        c = {p: v * (1 + rng.gauss(0, 0.05)) for p, v in base.items()}
        c["pm25"], c["pm10"] = mean24(series, sid, "pm25"), mean24(series, sid, "pm10")
        conc[sid] = {p: (r(v, 2) if p == "co" else r(v)) for p, v in c.items()}
    for sid, _n, _la, _ln, _b, _h in SIMULATED:
        conc[sid] = {"pm25": r(mean24(series, sid, "pm25")), "pm10": r(mean24(series, sid, "pm10"))}
    return conc


def naqi_obj(c: dict[str, float], provenance: dict) -> dict:
    res = naqi_engine.compute(c)
    return {"value": res.value, "band": res.band, "dominant": res.dominant, "sufficient": res.sufficient,
            "sub_indices": res.sub_indices, "provenance": provenance}


def build_stations(conc: dict) -> list[dict]:
    out = []
    for sid, name, lat, lng, _b in STATIONS:
        p = prov("stations.json", "observed", "openaq", "station", observed_at=NOW, averaging="24h", quality=0.92,
                 unc={"kind": "quality", "level": "high", "note": "reference station; range and completeness checks passed"})
        out.append({"id": sid, "name": name, "lat": lat, "lng": lng, "ward_id": nearest_ward(lat, lng), "kind": "reference",
                    "provider": "openaq", "is_simulated": False, "health": "ok", "naqi": naqi_obj(conc[sid], p)})
    for sid, name, lat, lng, _b, health in SIMULATED:
        q = 0.3 if health == "flatline" else 0.6
        note = "flatline for the last 10 h" if health == "flatline" else "simulated low-cost PM sensor"
        p = prov("stations.json", "simulated", "sensor-sim", "station", observed_at=NOW, averaging="24h", quality=q,
                 unc={"kind": "quality", "level": "low" if health == "flatline" else "medium", "note": note}, simulated=True)
        out.append({"id": sid, "name": name, "lat": lat, "lng": lng, "ward_id": nearest_ward(lat, lng), "kind": "simulated",
                    "provider": "sensor-sim", "is_simulated": True, "health": health, "naqi": naqi_obj(conc[sid], p)})
    return out


def idw(lat: float, lng: float, values: dict[str, float], k: int = 4) -> tuple[float, float]:
    """Inverse-distance (power 2) estimate from the k nearest reference stations; returns (value, nearest km)."""
    pts = sorted(((haversine_km(lat, lng, la, ln), values[sid]) for sid, _n, la, ln, _b in STATIONS if sid in values))[:k]
    if pts[0][0] < 0.05:
        return pts[0][1], pts[0][0]
    w = [1 / d ** 2 for d, _ in pts]
    return sum(wi * v for wi, (_, v) in zip(w, pts)) / sum(w), pts[0][0]


def build_ward_naqi(conc: dict) -> list[dict]:
    out = []
    for wid, _name, _zone, lat, lng in LOCALITIES:
        c = {}
        nearest_km = 0.0
        for pol in ("pm25", "pm10", "no2", "so2", "co", "o3", "nh3"):
            v, nearest_km = idw(lat, lng, {sid: conc[sid][pol] for sid, *_ in STATIONS})
            c[pol] = r(v, 2) if pol == "co" else r(v)
        val = naqi_engine.compute(c).value
        spread = 8 + 0.08 * val + 1.5 * nearest_km
        p = prov("air_wards.json", "interpolated", "vayunetra-idw@v0", "ward", observed_at=NOW, averaging="24h",
                 quality=r(max(0.4, 0.95 - 0.04 * nearest_km), 2),
                 unc={"kind": "interval", "low": r(max(0, val - spread)), "high": r(val + spread),
                      "note": f"IDW from 4 nearest reference stations; nearest {nearest_km:.1f} km"})
        out.append({"ward_id": wid, "naqi": naqi_obj(c, p)})
    return out


def build_weather() -> dict:
    return {"temp_c": 28.4, "rh": 48, "wind_speed_ms": 2.4, "wind_dir_deg": 75, "pressure_hpa": 1013.2, "blh_m": 820,
            "precip_mm": 0, "provenance": prov("weather_now.json", "modelled", "open-meteo-weather", "grid-11km",
                                               observed_at=NOW, averaging="1h")}


def build_air_now(series: dict, conc: dict, ward_naqi: list[dict], weather: dict) -> list[dict]:
    by_ward = {w["ward_id"]: w["naqi"] for w in ward_naqi}
    out = []
    for wid, name, _zone, lat, lng in LOCALITIES:
        sid = min(STATIONS, key=lambda st: haversine_km(lat, lng, st[2], st[3]))[0]
        readings = []
        for pol in ("pm25", "pm10", "no2", "so2", "co", "o3", "nh3"):
            if pol in ("pm25", "pm10"):
                v = series[sid][pol][-1]["value"]
            else:
                v = conc[sid][pol] * diurnal(CLOCK.hour) * 0.95
                v = r(v, 2) if pol == "co" else r(v)
            readings.append({"station_id": sid, "pollutant": pol, "value": v, "unit": naqi_engine.UNITS[pol],
                             "provenance": prov("air_now.json", "observed", "openaq", "station", observed_at=NOW,
                                                averaging="1h", quality=0.92)})
        naqi = json.loads(json.dumps(by_ward[wid]))
        naqi["provenance"]["lineage"] = ["fixture:air_now.json"]
        wx = json.loads(json.dumps(weather))
        wx["provenance"]["lineage"] = ["fixture:air_now.json"]
        out.append({"place": {"ward_id": wid, "name": name, "lat": lat, "lng": lng}, "naqi": naqi, "readings": readings,
                    "weather": wx, "cigarettes_equiv": r(conc[sid]["pm25"] / 22, 1)})
    return out


def build_grid(series: dict) -> dict:
    out = {}
    x0, y0, x1, y1 = GRID_BBOX
    step = 0.025
    for pol in ("pm25", "pm10"):
        latest = {sid: series[sid][pol][-1]["value"] for sid, *_ in STATIONS}
        feats = []
        ny, nx = round((y1 - y0) / step) + 1, round((x1 - x0) / step) + 1
        for iy in range(ny):
            for ix in range(nx):
                lat, lng = r(y0 + iy * step, 4), r(x0 + ix * step, 4)
                v, d = idw(lat, lng, latest)
                spread = r(0.06 * v + 2.2 * d)
                feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [lng, lat]},
                              "properties": {"value": r(v), "provenance": prov(
                                  "grid.json", "interpolated", "vayunetra-idw@v0", "grid-2.5km", observed_at=NOW,
                                  averaging="1h", unc={"kind": "interval", "low": r(max(0, v - spread)), "high": r(v + spread)})}})
        out[pol] = {"type": "FeatureCollection", "features": feats}
    return out


def build_wind_field(weather: dict) -> list[dict]:
    lo1, lo2, la1, la2, d = 78.2, 78.7, 17.6, 17.2, 0.1
    nx, ny = round((lo2 - lo1) / d) + 1, round((la1 - la2) / d) + 1
    u, v = [], []
    for iy in range(ny):          # north to south
        for ix in range(nx):      # west to east
            spd = weather["wind_speed_ms"] * (1 + rng.gauss(0, 0.12))
            direc = math.radians(weather["wind_dir_deg"] + rng.gauss(0, 8) + 4 * iy)
            u.append(r(-spd * math.sin(direc), 2))  # wind direction is where it blows FROM
            v.append(r(-spd * math.cos(direc), 2))

    def rec(num: int, name: str, data: list[float]) -> dict:
        return {"header": {"parameterCategory": 2, "parameterNumber": num, "parameterNumberName": name,
                           "parameterUnit": "m.s-1", "nx": nx, "ny": ny, "lo1": lo1, "la1": la1, "lo2": lo2, "la2": la2,
                           "dx": d, "dy": d, "refTime": NOW}, "data": data}
    return [rec(2, "eastward_wind", u), rec(3, "northward_wind", v)]


def build_fires() -> list[dict]:
    rows = [("firms-fx-001", 17.8612, 78.9531, 6, 14.2, "nominal"), ("firms-fx-002", 18.2104, 79.1187, 14, 31.8, "high"),
            ("firms-fx-003", 17.6195, 78.1502, 20, 6.1, "low"), ("firms-fx-004", 16.9512, 79.4033, 40, 9.7, "nominal")]
    out = []
    for fid, lat, lng, ago, frp, conf in rows:
        t = iso(CLOCK - timedelta(hours=ago))
        out.append({"id": fid, "lat": lat, "lng": lng, "detected_at": t, "frp": frp, "confidence": conf,
                    "provenance": prov("fires.json", "observed", "nasa-firms", "point-375m", observed_at=t)})
    return out


def hexagon(lat: float, lng: float, km: float) -> list[list[float]]:
    dlat = km / 110.574
    dlng = km / (111.320 * math.cos(math.radians(lat)))
    ring = [[r(lng + dlng * math.cos(math.radians(a)), 5), r(lat + dlat * math.sin(math.radians(a)), 5)] for a in range(0, 360, 60)]
    return ring + [ring[0]]


def build_hotspots() -> list[dict]:
    specs = [("hs-fx-001", 17.4559, 78.4332, 1.4, 182.0, 3, "severe", [0.9, 0.25, 0.7, 0.6],
              [{"kind": "school", "name": "School near Sanathnagar (fixture)"}, {"kind": "hospital", "name": "Hospital near Moosapet (fixture)"}]),
             ("hs-fx-002", 17.5420, 78.4830, 1.1, 96.0, 5, "warning", [0.45, 0.4, 0.5, 0.2],
              [{"kind": "school", "name": "School near Kompally (fixture)"}])]
    out = []
    for hid, lat, lng, km, peak, dur, sev, f, sites in specs:
        names = ["severity", "duration", "population", "sensitive_sites"]
        weights = [0.4, 0.2, 0.25, 0.15]
        wards = sorted({w[0] for w in LOCALITIES if haversine_km(lat, lng, w[3], w[4]) <= 3.0} | {nearest_ward(lat, lng)})
        out.append({"id": hid, "centroid": [lng, lat], "polygon": {"type": "Polygon", "coordinates": [hexagon(lat, lng, km)]},
                    "ward_ids": wards, "peak_pm25": peak, "duration_h": dur, "severity": sev,
                    "exposure_priority": r(math.prod(f), 3),
                    "factors": [{"name": n, "value": v, "weight": w} for n, v, w in zip(names, f, weights)],
                    "sensitive_sites": sites,
                    "provenance": prov("hotspots.json", "interpolated", "vayunetra-hotspots@v0", "grid-1km", observed_at=NOW,
                                       averaging="1h", unc={"kind": "interval", "low": r(peak * 0.85), "high": r(peak * 1.12),
                                                            "note": "peak PM2.5 interpolation error"})})
    return out


def build_forecasts() -> list[dict]:
    out = []
    horizons = list(range(1, 25)) + [48, 72]
    for pol, base, scale in (("pm25", 62.0, 1.0), ("pm10", 118.0, 1.0), ("naqi", 0.0, 1.0)):
        pts = []
        for h in horizons:
            t = CLOCK + timedelta(hours=h)
            if pol == "naqi":
                pm = 62.0 * diurnal(t.hour)
                p50 = float(naqi_engine.compute({"pm25": pm, "pm10": pm * 1.9, "no2": 34}).value)
            else:
                p50 = base * diurnal(t.hour) * scale
            width = 0.12 + 0.012 * min(h, 24) + (0.08 if h > 24 else 0)
            pt = {"valid_at": iso(t), "horizon_h": h, "p10": r(p50 * (1 - width)), "p50": r(p50), "p90": r(p50 * (1 + width * 1.3))}
            if pol != "naqi":
                pt["cams"] = r(p50 * 0.82 + 6)
                pt["persistence"] = r(base * diurnal(CLOCK.hour))
            pts.append(pt)
        out.append({"target": {"kind": "ward", "id": "W-KKP-03"}, "pollutant": pol, "issued_at": NOW, "model_version": "fixture-0",
                    "points": pts,
                    "drivers": [{"feature": "lag_1h", "impact": 0.41}, {"feature": "blh_m", "impact": -0.22},
                                {"feature": "wind_speed_ms", "impact": -0.17}, {"feature": "hour_of_day", "impact": 0.12},
                                {"feature": "cams_pm25", "impact": 0.08}],
                    "provenance": prov("forecasts.json", "forecast", "vayunetra-forecast@fixture", "ward", averaging="1h",
                                       unc={"kind": "interval", "note": "p10-p90"})})
    return out


def build_episodes() -> list[dict]:
    p = lambda: prov("episodes.json", "forecast", "vayunetra-forecast@fixture", "ward",  # noqa: E731
                     unc={"kind": "interval", "note": "probability from p10-p90 forecast"})
    return [
        {"ward_id": "W-KKP-03", "threshold": 200, "probability": 0.62, "start_at": iso(CLOCK + timedelta(hours=10)),
         "peak_at": iso(CLOCK + timedelta(hours=15)), "peak_value": 238, "duration_h": 9, "graded_stage": "I", "provenance": p()},
        {"ward_id": "W-KKP-04", "threshold": 200, "probability": 0.28, "start_at": iso(CLOCK + timedelta(hours=12)),
         "peak_at": iso(CLOCK + timedelta(hours=16)), "peak_value": 207, "duration_h": 4, "provenance": p()},
        {"ward_id": "W-CHR-01", "threshold": 200, "probability": 0.12, "provenance": p()},
    ]


def build_events() -> list[dict]:
    st = next(s for s in STATIONS if s[0] == SPIKE_STATION)
    kom = next(s for s in STATIONS if s[0] == "st-kompally")
    return [
        {"id": "evt-fx-0001", "ward_id": nearest_ward(st[2], st[3]), "lat": st[2], "lng": st[3], "pollutant": "pm25",
         "value": SPIKE[2], "baseline": 61.0, "z": 4.6, "detected_at": iso(CLOCK - timedelta(hours=2)),
         "station_ids": [SPIKE_STATION, "sim-01"], "severity": "severe", "is_replay": False},
        {"id": "evt-fx-0002", "ward_id": nearest_ward(kom[2], kom[3]), "lat": kom[2], "lng": kom[3], "pollutant": "pm10",
         "value": 214.0, "baseline": 108.0, "z": 3.1, "detected_at": iso(CLOCK - timedelta(hours=30)),
         "station_ids": ["st-kompally"], "severity": "warning", "is_replay": False},
    ]


def build_metrics() -> list[dict]:
    split = "fixture (placeholder until A13)"
    out = []
    for h, mae, pers, cams in ((1, 6.8, 7.9, 14.2), (6, 12.4, 18.6, 15.1), (12, 15.9, 24.3, 16.8), (24, 19.7, 22.1, 18.9)):
        out.append({"model": "forecast_pm25", "version": "fixture-0", "metric": "mae", "horizon_h": h, "value": mae,
                    "baseline": {"name": "persistence", "value": pers}, "split": split, "computed_at": NOW})
        out.append({"model": "forecast_pm25", "version": "fixture-0", "metric": "mae", "horizon_h": h, "value": mae,
                    "baseline": {"name": "cams", "value": cams}, "split": split, "computed_at": NOW})
        out.append({"model": "forecast_pm25", "version": "fixture-0", "metric": "p10_p90_coverage", "horizon_h": h,
                    "value": r(0.83 - 0.004 * h, 3), "split": split, "computed_at": NOW})
    out += [{"model": "anomaly", "version": "fixture-0", "metric": "precision", "value": 0.86, "split": split, "computed_at": NOW},
            {"model": "anomaly", "version": "fixture-0", "metric": "recall", "value": 0.79, "split": split, "computed_at": NOW}]
    return out


def build_sources() -> list[dict]:
    def src(provider, ago_min, simulated, licence):
        return {"provider": provider, "last_success": iso(CLOCK - timedelta(minutes=ago_min)), "freshness_min": ago_min,
                "is_simulated": simulated, "licence": licence, "ok": True}
    return [src("openaq", 18, False, "CC BY 4.0 (OpenAQ); underlying CPCB/TSPCB data"),
            src("open-meteo-cams", 42, False, "CC BY 4.0 (Open-Meteo, CAMS / Copernicus)"),
            src("open-meteo-weather", 42, False, "CC BY 4.0 (Open-Meteo)"),
            src("nasa-firms", 95, False, "NASA open data (cite LANCE FIRMS)"),
            src("osm", 1440, False, "ODbL 1.0 (OpenStreetMap contributors)"),
            src("sensor-sim", 5, True, "VayuNetra simulated data")]


def build_features() -> dict:
    def f(fid, kind, name, gtype, coords):
        return {"type": "Feature", "geometry": {"type": gtype, "coordinates": coords},
                "properties": {"id": fid, "kind": kind, "name": name, "source": "fixture"}}
    feats = [
        f("rd-fx-1", "roads_major", "Major road (fixture) Kukatpally-Ameerpet", "LineString",
          [[78.4138, 17.4849], [78.4258, 17.4636], [78.4482, 17.4375], [78.4664, 17.4447]]),
        f("rd-fx-2", "roads_major", "Major road (fixture) Mehdipatnam-LB Nagar", "LineString",
          [[78.4312, 17.3959], [78.4760, 17.3920], [78.5247, 17.3688], [78.5522, 17.3457]]),
        f("ind-fx-1", "industrial", "Industrial area (fixture) near Sanathnagar", "Polygon",
          [[[78.4280, 17.4600], [78.4400, 17.4600], [78.4400, 17.4520], [78.4280, 17.4520], [78.4280, 17.4600]]]),
        f("ind-fx-2", "industrial", "Industrial area (fixture) near Nacharam", "Polygon",
          [[[78.5540, 17.4340], [78.5660, 17.4340], [78.5660, 17.4250], [78.5540, 17.4250], [78.5540, 17.4340]]]),
        f("con-fx-1", "construction", "Construction site (fixture) near Moosapet", "Point", [78.4290, 17.4610]),
        f("con-fx-2", "construction", "Construction site (fixture) near Gachibowli", "Point", [78.3520, 17.4380]),
        f("sch-fx-1", "school", "School (fixture) near Sanathnagar", "Point", [78.4350, 17.4575]),
        f("sch-fx-2", "school", "School (fixture) near Kompally", "Point", [78.4850, 17.5390]),
        f("sch-fx-3", "school", "School (fixture) near Charminar", "Point", [78.4730, 17.3630]),
        f("hos-fx-1", "hospital", "Hospital (fixture) near Moosapet", "Point", [78.4240, 17.4650]),
        f("hos-fx-2", "hospital", "Hospital (fixture) near Secunderabad", "Point", [78.4990, 17.4380]),
    ]
    return {"type": "FeatureCollection", "features": feats}


def main() -> None:
    series = build_series()
    conc = station_conc(series)
    ward_naqi = build_ward_naqi(conc)
    weather = build_weather()
    files = {
        "meta.json": {"fixture_clock": NOW, "generator": GENERATOR,
                      "note": "Stub data for DATA_MODE=fixtures. Plausible, NOT measurements. Every provenance has lineage fixture:<file>."},
        "wards.json": build_wards(),
        "features.json": build_features(),
        "stations.json": build_stations(conc),
        "air_now.json": build_air_now(series, conc, ward_naqi, weather),
        "air_wards.json": ward_naqi,
        "series.json": series,
        "grid.json": build_grid(series),
        "weather_now.json": weather,
        "wind_field.json": build_wind_field(weather),
        "fires.json": build_fires(),
        "hotspots.json": build_hotspots(),
        "forecasts.json": build_forecasts(),
        "episodes.json": build_episodes(),
        "events.json": build_events(),
        "metrics.json": build_metrics(),
        "sources.json": build_sources(),
    }
    assert set(files) == set(fx.FIXTURES), set(files) ^ set(fx.FIXTURES)
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        TypeAdapter(fx.FIXTURES[name]).validate_python(data)  # never write a fixture that breaks the contract
        compact = name in ("series.json", "grid.json")
        text = json.dumps(data, ensure_ascii=False, indent=None if compact else 1, separators=(",", ":") if compact else None)
        (FIXTURES_DIR / name).write_text(text + "\n", encoding="utf-8", newline="\n")
        print(f"wrote {name:18s} {len(text) / 1024:7.1f} KB")


if __name__ == "__main__":
    main()
