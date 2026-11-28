"""A1: build data/geo/ from open sources (run once; outputs are committed so the API never needs the network for geo).

  wards.geojson              GHMC wards (OpenStreetMap admin_level 10 relations, via datameet/Municipal_Spatial_Data)
  features/<kind>.geojson    OSM layers via Overpass: roads_major, industrial, construction, school, hospital

Downloads go to a fresh temporary directory and are only parsed as JSON. Industrial and construction features are
stored WITHOUT names (master §2.4: never a named facility); schools, hospitals and roads keep their names.
Licence: ODbL 1.0, (c) OpenStreetMap contributors (see data/geo/README.md).

Usage (from services/api):  .venv/Scripts/python scripts/build_geo.py [--skip-features]
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vayunetra_api import geo  # noqa: E402
from vayunetra_api import schemas as s  # noqa: E402
from vayunetra_api.core.config import GEO_DIR  # noqa: E402

WARDS_URL = "https://raw.githubusercontent.com/datameet/Municipal_Spatial_Data/master/Hyderabad/ghmc-wards.geojson"
OVERPASS = "https://overpass-api.de/api/interpreter"
UA = {"User-Agent": "vayunetra-build-geo/0.1"}

QUERIES = {
    "roads_major": 'way["highway"~"^(motorway|trunk|primary)$"]({bb});out geom;',
    "industrial": '(way["landuse"="industrial"]({bb});relation["landuse"="industrial"]({bb}););out geom;',
    "construction": '(way["landuse"="construction"]({bb});way["building"="construction"]({bb}););out geom;',
    "school": 'nwr["amenity"="school"]({bb});out center tags;',
    "hospital": '(nwr["amenity"="hospital"]({bb});nwr["healthcare"="hospital"]({bb}););out center tags;',
}
KEEP_NAMES = {"roads_major", "school", "hospital"}


def _round_ring(ring):
    out = []
    for p in ring:
        q = [round(p[0], 5), round(p[1], 5)]
        if not out or out[-1] != q:
            out.append(q)
    return out


def build_wards(tmp: Path) -> dict:
    raw = tmp / "ghmc-wards.geojson"
    raw.write_bytes(httpx.get(WARDS_URL, headers=UA, timeout=60, follow_redirects=True).content)
    src = json.loads(raw.read_text(encoding="utf-8"))
    feats, seen = [], set()
    for f in src["features"]:
        name = f["properties"].get("name", "")
        m = re.match(r"\s*Ward\s+(\d+)\s+(.*)", name)
        if not m or f["geometry"]["type"] not in ("Polygon", "MultiPolygon"):
            continue
        no, wname = int(m.group(1)), m.group(2).strip()
        wid = f"W{no:03d}"
        if wid in seen:
            continue
        seen.add(wid)
        g = f["geometry"]
        if g["type"] == "Polygon":
            g = {"type": "Polygon", "coordinates": [_round_ring(r) for r in g["coordinates"]]}
        else:
            g = {"type": "MultiPolygon", "coordinates": [[_round_ring(r) for r in p] for p in g["coordinates"]]}
        lng, lat = geo.centroid(g)
        feats.append({"type": "Feature", "geometry": g,
                      "properties": {"id": wid, "name": wname, "centroid": [round(lng, 5), round(lat, 5)]}})
    feats.sort(key=lambda f: f["properties"]["id"])
    fc = {"type": "FeatureCollection", "features": feats}
    s.WardCollection.model_validate(fc)
    return fc


def city_bbox(wards: dict, pad: float = 0.02) -> tuple[float, float, float, float]:
    boxes = [geo.bbox(f["geometry"]) for f in wards["features"]]
    return (min(b[0] for b in boxes) - pad, min(b[1] for b in boxes) - pad,
            max(b[2] for b in boxes) + pad, max(b[3] for b in boxes) + pad)


def overpass(query: str, tmp: Path, kind: str) -> dict:
    for attempt in range(4):
        try:
            r = httpx.post(OVERPASS, data={"data": f"[out:json][timeout:180];{query}"}, headers=UA, timeout=240)
            if r.status_code == 200:
                (tmp / f"{kind}.json").write_bytes(r.content)
                return r.json()
            print(f"  overpass {kind}: HTTP {r.status_code}, retrying")
        except httpx.HTTPError as e:
            print(f"  overpass {kind}: {type(e).__name__}, retrying")
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"Overpass failed for {kind}")


def element_feature(el: dict, kind: str) -> dict | None:
    fid = f"osm:{el['type']}/{el['id']}"
    tags = el.get("tags", {})
    geom = None
    if el["type"] == "node":
        geom = {"type": "Point", "coordinates": [round(el["lon"], 5), round(el["lat"], 5)]}
    elif "center" in el:
        geom = {"type": "Point", "coordinates": [round(el["center"]["lon"], 5), round(el["center"]["lat"], 5)]}
    elif el["type"] == "way" and el.get("geometry"):
        coords = _round_ring([[p["lon"], p["lat"]] for p in el["geometry"]])
        closed = len(coords) >= 4 and coords[0] == coords[-1]
        if kind == "roads_major":
            geom = {"type": "LineString", "coordinates": coords} if len(coords) >= 2 else None
        elif closed:
            geom = {"type": "Polygon", "coordinates": [coords]}
    elif el["type"] == "relation" and "bounds" in el:
        b = el["bounds"]
        geom = {"type": "Point", "coordinates": [round((b["minlon"] + b["maxlon"]) / 2, 5), round((b["minlat"] + b["maxlat"]) / 2, 5)]}
    if geom is None:
        return None
    props = {"id": fid, "kind": kind, "source": "osm"}
    name = tags.get("name:en") or tags.get("name") or (tags.get("ref") if kind == "roads_major" else None)
    if kind in KEEP_NAMES and name:
        props["name"] = name
    return {"type": "Feature", "geometry": geom, "properties": props}


def main() -> None:
    GEO_DIR.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="vn-geo-"))
    print("downloads ->", tmp)
    wards = build_wards(tmp)
    (GEO_DIR / "wards.geojson").write_text(json.dumps(wards, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    print(f"wards: {len(wards['features'])}")
    if "--skip-features" in sys.argv:
        return
    w, so, e, n = city_bbox(wards)
    bb = f"{so:.4f},{w:.4f},{n:.4f},{e:.4f}"
    (GEO_DIR / "features").mkdir(exist_ok=True)
    for kind, q in QUERIES.items():
        data = overpass(q.format(bb=bb), tmp, kind)
        feats = [f for f in (element_feature(el, kind) for el in data.get("elements", [])) if f]
        fc = {"type": "FeatureCollection", "features": feats}
        s.MapFeatureCollection.model_validate(fc)
        (GEO_DIR / "features" / f"{kind}.geojson").write_text(json.dumps(fc, separators=(",", ":")) + "\n",
                                                               encoding="utf-8", newline="\n")
        print(f"{kind}: {len(feats)} features")
        time.sleep(5)  # be polite to the public Overpass instance


if __name__ == "__main__":
    main()
