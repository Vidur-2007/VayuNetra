"""Geometry helpers in plain Python (no GIS dependency). Coordinates are [lng, lat] like GeoJSON.
Distances use the haversine formula; planar operations (centroid, point-in-polygon, hull) are fine at city scale."""
from __future__ import annotations

import math
from collections.abc import Iterable, Sequence

EARTH_KM = 6371.0088

Pt = Sequence[float]  # [lng, lat]


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_KM * math.asin(min(1.0, math.sqrt(a)))


def bearing_deg(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Initial bearing from point 1 to point 2, degrees clockwise from north."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lng2 - lng1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def km_to_deg(km: float, lat: float) -> tuple[float, float]:
    """(dlng, dlat) degrees for a distance in km at a latitude."""
    return km / (111.320 * math.cos(math.radians(lat))), km / 110.574


def ring_area_centroid(ring: Sequence[Pt]) -> tuple[float, float, float]:
    """Signed planar area and centroid (lng, lat) of a closed or open ring (shoelace)."""
    a = cx = cy = 0.0
    n = len(ring)
    for i in range(n):
        x0, y0 = ring[i][0], ring[i][1]
        x1, y1 = ring[(i + 1) % n][0], ring[(i + 1) % n][1]
        cross = x0 * y1 - x1 * y0
        a += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    a /= 2
    if abs(a) < 1e-15:
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]
        return 0.0, sum(xs) / n, sum(ys) / n
    return a, cx / (6 * a), cy / (6 * a)


def polygons_of(geometry: dict) -> list[list[list[Pt]]]:
    """Polygon / MultiPolygon geometry -> list of polygons (each a list of rings)."""
    t = geometry["type"]
    if t == "Polygon":
        return [geometry["coordinates"]]
    if t == "MultiPolygon":
        return list(geometry["coordinates"])
    return []


def centroid(geometry: dict) -> tuple[float, float]:
    """(lng, lat) centroid. Polygons: area-weighted over outer rings; lines/points: vertex mean."""
    polys = polygons_of(geometry)
    if polys:
        tot = sx = sy = 0.0
        for poly in polys:
            a, x, y = ring_area_centroid(poly[0])
            tot += abs(a)
            sx += abs(a) * x
            sy += abs(a) * y
        if tot > 0:
            return sx / tot, sy / tot
    pts = list(vertices(geometry))
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def area_km2(geometry: dict) -> float:
    total = 0.0
    for poly in polygons_of(geometry):
        for k, ring in enumerate(poly):
            a, _, y = ring_area_centroid(ring)
            dx, dy = km_to_deg(1, y)
            km2 = abs(a) / (dx * dy)
            total += km2 if k == 0 else -km2
    return max(total, 0.0)


def vertices(geometry: dict) -> Iterable[Pt]:
    t, c = geometry["type"], geometry["coordinates"]
    if t == "Point":
        yield c
    elif t in ("LineString", "MultiPoint"):
        yield from c
    elif t in ("Polygon", "MultiLineString"):
        for ring in c:
            yield from ring
    elif t == "MultiPolygon":
        for poly in c:
            for ring in poly:
                yield from ring


def bbox(geometry: dict) -> tuple[float, float, float, float]:
    pts = list(vertices(geometry))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _in_ring(x: float, y: float, ring: Sequence[Pt]) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi, xj, yj = ring[i][0], ring[i][1], ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def point_in_geometry(lng: float, lat: float, geometry: dict) -> bool:
    for poly in polygons_of(geometry):
        if _in_ring(lng, lat, poly[0]) and not any(_in_ring(lng, lat, hole) for hole in poly[1:]):
            return True
    return False


def _seg_dist_km(lat: float, lng: float, a: Pt, b: Pt) -> float:
    """Distance from a point to segment a-b (local equirectangular projection)."""
    kx = 111.320 * math.cos(math.radians(lat))
    ky = 110.574
    px, py = 0.0, 0.0
    ax, ay = (a[0] - lng) * kx, (a[1] - lat) * ky
    bx, by = (b[0] - lng) * kx, (b[1] - lat) * ky
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(ax + t * dx, ay + t * dy)


def distance_km(lat: float, lng: float, geometry: dict) -> float:
    """Shortest distance from a point to a geometry (0 inside polygons)."""
    t, c = geometry["type"], geometry["coordinates"]
    if t == "Point":
        return haversine_km(lat, lng, c[1], c[0])
    if t == "MultiPoint":
        return min(haversine_km(lat, lng, p[1], p[0]) for p in c)
    if t in ("Polygon", "MultiPolygon") and point_in_geometry(lng, lat, geometry):
        return 0.0
    lines: list[Sequence[Pt]]
    if t == "LineString":
        lines = [c]
    elif t in ("MultiLineString", "Polygon"):
        lines = list(c)
    else:
        lines = [ring for poly in c for ring in poly]
    return min(_seg_dist_km(lat, lng, line[i], line[i + 1]) for line in lines for i in range(len(line) - 1))


def convex_hull(points: Iterable[Pt]) -> list[list[float]]:
    """Closed convex-hull ring (Andrew's monotone chain), counter-clockwise."""
    pts = sorted({(p[0], p[1]) for p in points})
    if len(pts) <= 2:
        ring = [list(p) for p in pts]
        return ring + [ring[0]] if ring else []

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper: list = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    ring = [list(p) for p in lower[:-1] + upper[:-1]]
    return ring + [ring[0]]
