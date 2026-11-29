"""Small deterministic geo/time helpers shared by tools and engines."""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
SECTORS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def bearing_deg(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Initial bearing from point 1 to point 2, degrees clockwise from north."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lng2 - lng1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def angle_diff(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


def sector(deg: float) -> str:
    return SECTORS[int(((deg % 360) + 22.5) // 45) % 8]


def is_upwind(bearing_to_feature: float, wind_from_deg: float | None, half_width: float = 45.0) -> bool:
    """A feature is upwind when it lies in the sector the wind blows *from*."""
    return wind_from_deg is not None and angle_diff(bearing_to_feature, wind_from_deg) <= half_width


def move(lat: float, lng: float, bearing: float, km: float) -> tuple[float, float]:
    b = math.radians(bearing)
    dlat = km * math.cos(b) / 111.32
    dlng = km * math.sin(b) / (111.32 * max(0.01, math.cos(math.radians(lat))))
    return lat + dlat, lng + dlng


def vector_mean_dir(dirs_deg: list[float], speeds: list[float] | None = None) -> float | None:
    """Speed-weighted circular mean of wind-from directions."""
    if not dirs_deg:
        return None
    w = speeds or [1.0] * len(dirs_deg)
    x = sum(s * math.sin(math.radians(d)) for d, s in zip(dirs_deg, w))
    y = sum(s * math.cos(math.radians(d)) for d, s in zip(dirs_deg, w))
    if abs(x) < 1e-9 and abs(y) < 1e-9:
        return dirs_deg[-1]
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def ist_hour(dt: datetime) -> float:
    d = dt.astimezone(IST)
    return d.hour + d.minute / 60


def is_rush_hour(dt: datetime) -> bool:
    h = ist_hour(dt)
    return 8 <= h < 11 or 17 <= h < 21


# Festival calendar (dates are public facts; used as timing evidence and classifier features).
FESTIVALS = {
    # date (IST) : (name, kind)
    "2024-10-31": ("Diwali", "fireworks"), "2025-10-20": ("Diwali", "fireworks"), "2026-11-08": ("Diwali", "fireworks"),
    "2025-01-13": ("Bhogi", "bonfire"), "2026-01-14": ("Bhogi", "bonfire"),
    "2024-12-31": ("New Year's Eve", "fireworks"), "2025-12-31": ("New Year's Eve", "fireworks"),
    "2026-12-31": ("New Year's Eve", "fireworks"),
    "2025-10-02": ("Dussehra", "fireworks"),
}


def festival_at(dt: datetime) -> tuple[str, str] | None:
    """Festival whose typical emission window covers dt: fireworks evenings 18:00–02:00, bonfire mornings 04:00–10:00."""
    d = dt.astimezone(IST)
    h = d.hour
    same = FESTIVALS.get(d.strftime("%Y-%m-%d"))
    prev = FESTIVALS.get((d - timedelta(days=1)).strftime("%Y-%m-%d"))
    if same and same[1] == "fireworks" and h >= 18:
        return same
    if prev and prev[1] == "fireworks" and h < 2:
        return prev
    if same and same[1] == "bonfire" and 4 <= h < 10:
        return same
    return None


def utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
