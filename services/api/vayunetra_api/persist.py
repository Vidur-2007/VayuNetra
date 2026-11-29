"""Write-through of live-store rows to Supabase Postgres (tables from 0001_core.sql). Best effort, off the request path:
jobs run on one background thread, errors are logged and never break ingestion. Skipped when DATABASE_URL is empty.
Serverless: jobs run inline (a thread would be frozen with the function once the response is sent).
Every measurement row carries the §9.1 provenance columns. Replay stores are never persisted (they live in data/replay).
"""
from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterable
from concurrent.futures import Future, ThreadPoolExecutor

from sqlalchemy import text

from . import geodata
from . import schemas as s
from .core import db
from .core.config import get_settings

log = logging.getLogger("vayunetra.persist")
_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="persist")

PROV_COLS = ("origin, provider, is_simulated, observed_at, generated_at, resolution, averaging_period, quality_score, "
             "unc_kind, unc_low, unc_high, unc_level, lineage, stale")
PROV_VALS = (":origin, :provider, :is_simulated, :observed_at, :generated_at, :resolution, :averaging_period, "
             ":quality_score, :unc_kind, :unc_low, :unc_high, :unc_level, cast(:lineage as jsonb), :stale")


def prov_params(p: s.Provenance) -> dict:
    u = p.uncertainty
    return {"origin": p.origin, "provider": p.provider, "is_simulated": p.is_simulated, "observed_at": p.observed_at,
            "generated_at": p.generated_at, "resolution": p.resolution, "averaging_period": p.averaging_period,
            "quality_score": p.quality_score, "unc_kind": u.kind if u else None, "unc_low": u.low if u else None,
            "unc_high": u.high if u else None, "unc_level": u.level if u else None,
            "lineage": json.dumps(p.lineage or []), "stale": bool(p.stale)}


SQL = {
    "wards": """insert into wards (id, name, centroid, geom, source)
        values (:id, :name, st_point(:lng, :lat, 4326)::geography, st_multi(st_setsrid(st_geomfromgeojson(:geom), 4326)), 'osm')
        on conflict (id) do update set name = excluded.name, centroid = excluded.centroid, geom = excluded.geom, updated_at = now()""",
    "stations": """insert into stations (id, name, lat, lng, geog, ward_id, kind, provider, is_simulated, health, external_id, last_seen)
        values (:id, :name, :lat, :lng, st_point(:lng, :lat, 4326)::geography, :ward_id, :kind, :provider, :is_simulated, :health,
                :external_id, now())
        on conflict (id) do update set name = excluded.name, health = excluded.health, ward_id = excluded.ward_id, last_seen = now()""",
    "readings": f"""insert into readings (station_id, pollutant, value, unit, {PROV_COLS})
        values (:station_id, :pollutant, :value, :unit, {PROV_VALS})
        on conflict (station_id, pollutant, observed_at, provider, origin) do update
        set value = excluded.value, quality_score = excluded.quality_score, stale = excluded.stale, generated_at = excluded.generated_at""",
    "weather": f"""insert into weather (lat, lng, geog, cell_id, temp_c, rh, wind_speed_ms, wind_dir_deg, pressure_hpa, blh_m,
        precip_mm, {PROV_COLS})
        values (:lat, :lng, st_point(:lng, :lat, 4326)::geography, :cell_id, :temp_c, :rh, :wind_speed_ms, :wind_dir_deg,
        :pressure_hpa, :blh_m, :precip_mm, {PROV_VALS})
        on conflict (cell_id, observed_at, provider, origin) do update
        set temp_c = excluded.temp_c, rh = excluded.rh, wind_speed_ms = excluded.wind_speed_ms, wind_dir_deg = excluded.wind_dir_deg,
            stale = excluded.stale, generated_at = excluded.generated_at""",
    "grid_values": f"""insert into grid_values (cell_id, lat, lng, variable, value, unit, {PROV_COLS})
        values (:cell_id, :lat, :lng, :variable, :value, :unit, {PROV_VALS})
        on conflict (cell_id, variable, observed_at, provider, origin) do update
        set value = excluded.value, stale = excluded.stale, generated_at = excluded.generated_at""",
    "fires": f"""insert into fires (id, lat, lng, geog, detected_at, frp, confidence, {PROV_COLS})
        values (:id, :lat, :lng, st_point(:lng, :lat, 4326)::geography, :detected_at, :frp, :confidence, {PROV_VALS})
        on conflict (id) do nothing""",
    "pollution_events": """insert into pollution_events (id, ward_id, lat, lng, pollutant, value, baseline, z, detected_at,
        station_ids, severity, is_replay, method)
        values (:id, :ward_id, :lat, :lng, :pollutant, :value, :baseline, :z, :detected_at, :station_ids, :severity, :is_replay,
        cast(:method as jsonb))
        on conflict (id) do update set value = greatest(pollution_events.value, excluded.value),
            station_ids = excluded.station_ids, severity = excluded.severity""",
    "snapshots": """insert into snapshots (provider, key, payload, fetched_at) values (:provider, :key, cast(:payload as jsonb), :fetched_at)
        on conflict (provider, key) do update set payload = excluded.payload, fetched_at = excluded.fetched_at""",
    "model_metrics": """insert into model_metrics (model, version, metric, horizon_h, value, baseline_name, baseline_value, split, computed_at)
        select :model, :version, :metric, :horizon_h, :value, :baseline_name, :baseline_value, :split, :computed_at
        where not exists (select 1 from model_metrics where model = :model and version = :version and metric = :metric
            and horizon_h is not distinct from cast(:horizon_h as double precision)
            and baseline_name is not distinct from cast(:baseline_name as text) and computed_at = cast(:computed_at as timestamptz))""",
    "replay_state": """update replay_state set active = :active, episode_id = :episode_id, clock = :clock, step_h = :step_h,
        updated_at = now() where id = 1""",
}


def _run(table: str, rows: list[dict]) -> int:
    if not rows:
        return 0
    with db.get_engine().begin() as conn:
        conn.execute(text(SQL[table]), rows)
    return len(rows)


def submit(table: str, rows: Iterable[dict]) -> Future | None:
    """Queue an upsert. Returns None when no database is configured."""
    if not db.configured():
        return None
    rows = list(rows)

    def job():
        try:
            n = _run(table, rows)
            log.info("persisted %d %s rows", n, table)
            return n
        except Exception as e:  # never break ingestion; never log the URL
            log.warning("persist %s failed: %s: %s", table, type(e).__name__, str(e).splitlines()[0][:200])
            return 0
    if get_settings().serverless:
        done: Future = Future()
        done.set_result(job())
        return done
    return _pool.submit(job)


# -- row builders (pure: unit-tested without a database)

def ward_rows() -> list[dict]:
    return [{"id": w.id, "name": w.name, "lat": w.lat, "lng": w.lng, "geom": json.dumps(w.geometry)}
            for w in geodata.wards().values()]


def station_row(st) -> dict:
    return {"id": st.id, "name": st.name, "lat": st.lat, "lng": st.lng, "ward_id": st.ward_id, "kind": st.kind,
            "provider": st.provider, "is_simulated": st.is_simulated, "health": st.health, "external_id": st.external_id}


def reading_row(r: s.Reading) -> dict:
    return {"station_id": r.station_id, "pollutant": r.pollutant, "value": r.value, "unit": r.unit, **prov_params(r.provenance)}


def weather_row(cell, w: s.Weather) -> dict:
    return {"lat": cell.lat, "lng": cell.lng, "cell_id": cell.id, "temp_c": w.temp_c, "rh": w.rh,
            "wind_speed_ms": w.wind_speed_ms, "wind_dir_deg": w.wind_dir_deg, "pressure_hpa": w.pressure_hpa,
            "blh_m": w.blh_m, "precip_mm": w.precip_mm, **prov_params(w.provenance)}


def grid_row(cell, variable: str, gv) -> dict:
    return {"cell_id": cell.id, "lat": cell.lat, "lng": cell.lng, "variable": variable, "value": gv.value, "unit": gv.unit,
            **prov_params(gv.provenance)}


def fire_row(f: s.Fire) -> dict:
    return {"id": f.id, "lat": f.lat, "lng": f.lng, "detected_at": f.detected_at, "frp": f.frp, "confidence": f.confidence,
            **prov_params(f.provenance)}


def event_row(e: s.PollutionEvent, method: dict | None = None) -> dict:
    return {**e.model_dump(), "method": json.dumps(method or {})}


def flush_store(store, since, until) -> list[Future]:
    """Persist live-store rows observed in (since, until]: stations, readings, weather, CAMS grid, fires."""
    if store.is_replay or not db.configured():
        return []
    with store.lock:
        stations = [station_row(st) for st in store.stations.values()]
        readings = [reading_row(r) for ts in store.readings.values() for _, r in ts.window(since, until)]
        weather = [weather_row(store.weather_cells[cid], w) for cid, ts in store.weather.items() for _, w in ts.window(since, until)]
        grid = [grid_row(store.cams_cells[cid], var, gv) for (cid, var), ts in store.cams.items() for _, gv in ts.window(since, until)]
        fires = [fire_row(f) for f in store.fires.values()]
    futures = [submit("stations", stations), submit("readings", readings), submit("weather", weather),
               submit("grid_values", grid), submit("fires", fires)]
    return [f for f in futures if f is not None]


def run_sync(fn: Callable[[], object]) -> None:
    """Tests: wait for queued persistence."""
    _pool.submit(fn).result()
