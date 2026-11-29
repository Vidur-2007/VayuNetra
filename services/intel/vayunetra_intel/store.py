"""In-memory stub state for B-P0: every §8.2 endpoint answers from services/intel/fixtures/api/*.json.

Stateful enough for frontends to exercise the whole flow without A, an LLM or a database:
inject event → incident (investigating) → agent steps revealed over time on SSE → awaiting_approval →
approve → reporter steps + report + assignments + citizen alert → close.
New runs replay the Diwali template with ids rewritten. B4–B6 replace this with the LangGraph run + Postgres.
"""
from __future__ import annotations

import copy
import json
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from . import persist
from .config import FIXTURES_DIR, get_settings
from .ports import haversine_km, parse_dt
from .sse import intel_bus

OPEN_STATUSES = {"detected", "investigating", "awaiting_approval", "action_assigned", "verifying"}
TEMPLATE_INV = "inv_diwali_kkp"
TEMPLATE_INC = "inc_diwali_kkp"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _load(name: str) -> Any:
    return json.loads((FIXTURES_DIR / "api" / f"{name}.json").read_text(encoding="utf-8"))


class StubStore:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.reset()

    def reset(self) -> None:
        with self.lock:
            self.incidents: dict[str, dict] = {i["id"]: i for i in _load("incidents")}
            self.investigations: dict[str, dict] = {i["id"]: i for i in _load("investigations")}
            self.alerts: list[dict] = _load("alerts")
            self.reports: dict[str, dict] = {r["id"]: r for r in _load("citizen_reports")}
            self.assignments: list[dict] = _load("assignments")
            self.verifications: dict[str, dict] = {v["incident_id"]: v for v in _load("verifications")}
            from .engines.actions import catalogue
            self.actions: list[dict] = catalogue()
            self.scenario: dict = _load("scenario")
            self.brief: dict = _load("brief")
            self.metrics: list[dict] = _load("intel_metrics")
            self.assistant: dict = _load("assistant")
            self.report_template: dict = _load("report_template")
            self.reporter_steps: list[dict] = _load("reporter_steps")
            self.pollution_event: dict = _load("pollution_event")
            self.push_subscriptions: list[dict] = []
            self._template = copy.deepcopy(self.investigations[TEMPLATE_INV])
            self.event_stations: dict[str, list[str]] = {}     # incident id -> station ids of its events
            self.event_ids: dict[str, list[str]] = {}          # incident id -> PollutionEvent ids merged into it
            self.graph_assignments: dict[str, list[dict]] = {}  # investigation id -> reporter's assignments
            self.last_push: dict[str, dict] = {}               # alert id -> web push result
            self.approval_clock: dict[str, datetime] = {}      # incident id -> (virtual) time of approval

    # ---------- runs
    def _rewrite(self, obj: Any, inc_id: str, inv_id: str) -> Any:
        tag = inc_id.removeprefix("inc_")
        s = json.dumps(obj, ensure_ascii=False)
        s = s.replace(TEMPLATE_INV, inv_id).replace(TEMPLATE_INC, inc_id).replace("pf_diwali_", f"pf_{tag}_")
        s = s.replace("rep_diwali_kkp", f"rep_{tag}")
        return json.loads(s)

    def start_run(self, incident: dict) -> str:
        """Start a LangGraph investigation (agents/runs.py) for the incident."""
        from .agents import runs
        inc = dict(incident)
        inc["station_ids"] = self.event_stations.get(incident["id"], [])
        return runs.start(inc)

    def refresh(self, inv_id: str) -> dict | None:
        return self.investigations.get(inv_id)

    # ---------- incidents
    def list_incidents(self, status: str | None) -> list[dict]:
        with self.lock:
            rows = [i for i in self.incidents.values() if status is None or i["status"] == status]
            return sorted(rows, key=lambda i: i["detected_at"], reverse=True)

    def incident(self, inc_id: str) -> dict | None:
        with self.lock:
            inc = self.incidents.get(inc_id)
            if inc and inc.get("investigation_id"):
                self.refresh(inc["investigation_id"])
            return inc

    def investigation(self, inv_id: str) -> dict | None:
        return self.refresh(inv_id)

    def open_incident_for(self, event: dict) -> tuple[dict, bool]:
        """Open an incident for a PollutionEvent, or update the matching open one (same ward + pollutant ≤ 3 h)."""
        with self.lock:
            t = parse_dt(event["detected_at"])
            for inc in self.incidents.values():
                if inc["id"] not in self.event_ids:
                    continue            # fixture incidents are recorded examples, never live state to merge into
                if (inc["status"] in OPEN_STATUSES and inc["ward_id"] == event["ward_id"]
                        and inc["pollutant"] == event["pollutant"]
                        and abs((parse_dt(inc["detected_at"]) - t).total_seconds()) <= 3 * 3600):
                    if event["value"] > inc["peak_value"]:
                        inc["peak_value"] = event["value"]
                    stations = self.event_stations.setdefault(inc["id"], [])
                    stations += [s for s in event.get("station_ids") or [] if s not in stations]
                    self.event_ids.setdefault(inc["id"], []).append(event["id"])
                    persist.save_incident(inc, self.event_ids[inc["id"]])
                    intel_bus.publish("incident_updated", dict(inc))
                    return inc, False
            inc = {"id": f"inc_{event['id'].removeprefix('evt_')}", "kind": "spike", "ward_id": event["ward_id"],
                   "lat": event["lat"], "lng": event["lng"], "pollutant": event["pollutant"],
                   "peak_value": event["value"], "detected_at": event["detected_at"], "status": "detected",
                   "severity": event["severity"], "is_replay": event["is_replay"]}
            if inc["id"] in self.incidents:
                inc["id"] = f"{inc['id']}_{uuid.uuid4().hex[:4]}"
            self.incidents[inc["id"]] = inc
            self.event_stations[inc["id"]] = list(event.get("station_ids") or [])
            self.event_ids[inc["id"]] = [event["id"]]
            persist.save_incident(inc, self.event_ids[inc["id"]])
            intel_bus.publish("incident_opened", dict(inc))
        self.start_run(inc)
        return inc, True

    def approve(self, inc: dict, portfolio_id: str, note: str | None) -> dict:
        from . import ports
        from .agents import runs
        try:
            self.approval_clock[inc["id"]] = ports.replay_clock()
        except Exception:          # noqa: BLE001
            self.approval_clock[inc["id"]] = datetime.now(timezone.utc)
        if runs.attach(inc["investigation_id"], inc["id"]):
            inv = self.investigations[inc["investigation_id"]]
            pf = next(p for p in inv.get("portfolios", []) if p["id"] == portfolio_id)
            runs.resume(inc["investigation_id"], {"portfolio_id": portfolio_id, "note": note})
            runs.wait(inc["investigation_id"])
            with self.lock:
                self._after_approval(inc, inv, pf)
            return inv
        with self.lock:
            inv = self.investigations[inc["investigation_id"]]
            pf = next(p for p in inv.get("portfolios", []) if p["id"] == portfolio_id)
            seq = len(inv["steps"])
            for i, st in enumerate(self.reporter_steps, start=1):
                s = self._rewrite(dict(st), inc["id"], inv["id"])
                s["seq"] = seq + i
                s["at"] = now_iso()
                if s["kind"] == "step_started" and s["agent"] == "reporter" and note:
                    s["input"] = {"approval_note": note, "portfolio_id": portfolio_id}
                inv["steps"].append(s)
            report = self._rewrite(copy.deepcopy(self.report_template), inc["id"], inv["id"])
            inv["report"] = report
            inv["status"] = "finished"
            self._after_approval(inc, inv, pf)
            return inv

    def _after_approval(self, inc: dict, inv: dict, pf: dict) -> None:
        """Assignments for the approved portfolio + the citizen alert from the report (B11 adds web push)."""
        report = inv.get("report")
        rows = self.graph_assignments.pop(inv["id"], None)
        if rows:                                   # the reporter's assignments (B11) are the source of truth
            self.assignments = [a for a in self.assignments if a["incident_id"] != inc["id"]] + rows
            inc["status"] = "action_assigned"
            persist.save_incident(inc, self.event_ids.get(inc["id"]))
        else:
            self._assign(inc, pf)
        persist.save_assignments(inc["id"], [a for a in self.assignments if a["incident_id"] == inc["id"]], pf["id"])
        if report:
            alert = {"id": f"al_{uuid.uuid4().hex[:10]}", "audience": "citizen", "ward_id": inc["ward_id"],
                     "kind": "incident", "severity": "severe" if inc["severity"] != "warning" else "warning",
                     "message": report["alerts"], "created_at": now_iso(), "incident_id": inc["id"]}
            self.alerts.append(alert)
            persist.save_alert(alert)
            intel_bus.publish("alert_created", alert)
            from . import push
            self.last_push[alert["id"]] = push.send_alert(alert).as_dict()      # B13: push on approval
        intel_bus.publish("incident_updated", dict(inc))

    def _assign(self, inc: dict, pf: dict) -> list[dict]:
        acts = {a["id"]: a for a in self.actions}
        base = datetime.now(timezone.utc)
        self.assignments = [a for a in self.assignments if a["incident_id"] != inc["id"]]
        rows = []
        for aid in pf["actions"]:
            a = acts.get(aid, {"department": "GHMC", "lead_time_h": 4})
            rows.append({"id": f"asg_{uuid.uuid4().hex[:10]}", "incident_id": inc["id"], "action_id": aid,
                         "department": a["department"],
                         "deadline": (base + timedelta(hours=max(1.0, float(a["lead_time_h"])))).strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "status": "pending"})
        self.assignments += rows
        inc["status"] = "action_assigned"
        persist.save_incident(inc, self.event_ids.get(inc["id"]))
        return rows

    def assign(self, inc: dict, pf: dict) -> list[dict]:
        with self.lock:
            rows = self._assign(inc, pf)
            intel_bus.publish("incident_updated", inc)
            return rows

    def set_status(self, inc: dict, status: str, summary: str | None = None) -> dict:
        with self.lock:
            inc["status"] = status
            if summary:
                inc["summary"] = summary
            inv = self.investigations.get(inc.get("investigation_id") or "")
            if status == "dismissed" and inv and inv["status"] in ("running", "awaiting_approval"):
                inv["status"] = "finished"
                persist.save_investigation(inv)
            persist.save_incident(inc, self.event_ids.get(inc["id"]))
            intel_bus.publish("incident_updated", inc)
            return inc

    def portfolios_for(self, inc: dict) -> list[dict]:
        inv = self.investigations.get(inc.get("investigation_id") or "")
        pfs = (inv or {}).get("portfolios") or []
        if pfs:
            return pfs
        return self._rewrite(self._template["portfolios"], inc["id"], inc.get("investigation_id") or "inv_none")

    def link_report(self, lat: float, lng: float) -> dict | None:
        with self.lock:
            near = [i for i in self.incidents.values()
                    if i["status"] in OPEN_STATUSES and haversine_km(lat, lng, i["lat"], i["lng"]) <= 2.0]
            return max(near, key=lambda i: i["detected_at"]) if near else None


store = StubStore()
