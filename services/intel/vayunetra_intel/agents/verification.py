"""Verification inputs for an incident (B14): treatment time, treated + candidate ward series, normalised trend."""
from __future__ import annotations

from datetime import timedelta

from .. import ports
from ..engines import verification as V
from ..engines.actions import by_id
from ..ports import parse_dt


def treatment_time(incident: dict, store) -> object:
    """When the actions took effect: the (virtual) approval time + the fastest approved action's lead time;
    for incidents without a recorded approval, the detection time."""
    approved = store.approval_clock.get(incident["id"])
    if approved is None:
        return parse_dt(incident["detected_at"])
    rows = [a for a in store.assignments if a["incident_id"] == incident["id"]]
    acts = by_id()
    lead = min((acts[a["action_id"]]["lead_time_h"] for a in rows if a["action_id"] in acts), default=0)
    return approved + timedelta(hours=lead)


def _rows(readings) -> list[dict]:
    return [{"t": parse_dt(r.provenance.observed_at or r.provenance.generated_at), "value": r.value} for r in readings]


def verify_incident(incident: dict, store) -> dict:
    t0 = treatment_time(incident, store)
    hours = V.PRE_H + V.POST_H + 24
    treated = ports.ward_series(incident["ward_id"], "pm25", hours)
    if not treated:
        raise ValueError(f"no PM2.5 series for ward {incident['ward_id']}")
    candidates = {}
    for w in ports.ward_ids(incident["lat"], incident["lng"]):
        if w != incident["ward_id"]:
            try:
                rows = ports.ward_series(w, "pm25", hours)
            except Exception:      # noqa: BLE001 — one missing ward must not block verification
                continue
            if rows:
                candidates[w] = rows
    try:
        norm = [{"t": parse_dt(p.valid_at), "value": p.p50}
                for p in ports.weather_normalised(incident["ward_id"], "pm25", hours)]
    except Exception:              # noqa: BLE001 — A16 not available yet
        norm = None
    all_rows = treated + [r for rows in candidates.values() for r in rows]
    origins = {r.provenance.origin for r in all_rows}
    providers = [r.provenance.provider for r in treated]
    out = V.verify(incident["ward_id"], t0, _rows(treated), {w: _rows(r) for w, r in candidates.items()},
                   normalised=norm, origins=origins, simulated=any(r.provenance.is_simulated for r in treated),
                   providers=providers)
    return {"incident_id": incident["id"], **out}
