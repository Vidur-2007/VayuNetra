"""NASA FIRMS (free MAP_KEY): active fires over Telangana from VIIRS (SNPP, NOAA-20, NOAA-21) and MODIS.
Licence: NASA open data; cite LANCE FIRMS. The key is part of the URL path, so URLs are never logged or stored."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

from .. import provenance as pv
from .. import schemas as s
from ..core import clock
from ..core.config import get_settings
from ..store import Store
from .http import Fetched, fetch

BASE = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"
TELANGANA_BBOX = (77.2, 15.8, 81.3, 19.95)  # west, south, east, north
SOURCES = {"VIIRS_SNPP_NRT": "375m", "VIIRS_NOAA20_NRT": "375m", "VIIRS_NOAA21_NRT": "375m", "MODIS_NRT": "1km"}
VIIRS_CONF = {"l": "low", "n": "nominal", "h": "high"}


def enabled() -> bool:
    return bool(get_settings().firms_map_key)


def fetch_source(source: str, days: int) -> Fetched:
    bb = ",".join(str(x) for x in TELANGANA_BBOX)
    return fetch("nasa-firms", f"{source}-{days}d", f"{BASE}/{get_settings().firms_map_key}/{source}/{bb}/{days}",
                 as_text=True)


def parse(store: Store, source: str, f: Fetched) -> int:
    text = f.payload["text"]
    if not text.strip() or not text.lstrip().startswith("latitude"):
        return 0
    n = 0
    for row in csv.DictReader(io.StringIO(text)):
        try:
            lat, lng = float(row["latitude"]), float(row["longitude"])
            hhmm = row["acq_time"].zfill(4)
            t = datetime.strptime(f"{row['acq_date']} {hhmm}", "%Y-%m-%d %H%M").replace(tzinfo=timezone.utc)
        except (KeyError, ValueError):
            continue
        conf_raw = (row.get("confidence") or "").strip()
        conf = VIIRS_CONF.get(conf_raw, conf_raw or "unknown")
        frp = float(row["frp"]) if row.get("frp") else None
        fid = f"firms-{source.lower()}-{lat:.4f}-{lng:.4f}-{t:%Y%m%d%H%M}"
        store.add_fire(s.Fire(id=fid, lat=lat, lng=lng, detected_at=clock.iso(t), frp=frp, confidence=conf,
                              provenance=pv.make("observed", "nasa-firms", f"point-{SOURCES[source]}", observed_at=t,
                                                 lineage=[f"firms:{source}"], stale=f.stale)))
        n += 1
    return n
