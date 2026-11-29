"""reporter (B11): assignments for the approved portfolio, a cited markdown action plan and en/hi/te alerts.

- Regulations come from search_regulations (title + URL); the plan cites them as [R1], [R2] … .
- The LLM may write the plan (`report_plan`), but it is accepted only if every number in it appears in the facts
  it was given, every [Rn] exists and the wording rules hold; otherwise the deterministic plan is used.
- The alert is composed from engine values; the LLM translation must pass the glossary check (ai/glossary.py),
  else the fixed templates are used.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Callable

from .. import ports
from ..ai import gateway
from ..ai.fallbacks import SOURCE_LABEL, Markdown, Translation, check_wording, numbers_in
from ..ai.glossary import check_translation, compose, glossary_for, ward_label
from ..engines import actions as catalogue
from ..engines import mitigation as M

QUERIES = {
    "construction_dust": "GRAP construction dust sprinkling", "road_dust": "GRAP road dust sweeping sprinkling",
    "waste_burning": "open burning ban waste", "biomass_burning": "open burning ban", "other": "burning ban NCAP",
    "traffic": "vehicle traffic NO2 standard", "industry": "industry SO2 standard", "regional_transport": "NCAP city plan",
}


def make_assignments(incident: dict, portfolio: dict, now: datetime | None = None) -> list[dict]:
    acts = catalogue.by_id()
    now = now or datetime.now(timezone.utc)
    rows = []
    for i, aid in enumerate(portfolio.get("actions") or [], start=1):
        a = acts[aid]
        rows.append({"id": f"asg_{incident['id'].removeprefix('inc_')}_{i}", "incident_id": incident["id"],
                     "action_id": aid, "department": a["department"],
                     "deadline": (now + timedelta(hours=max(1.0, float(a["lead_time_h"])))).strftime("%Y-%m-%dT%H:%M:%SZ"),
                     "status": "pending"})
    return rows


def current_naqi(incident: dict) -> tuple[float, str]:
    try:
        n = ports.naqi_now(incident["ward_id"])
        return float(n.value), n.band
    except Exception:              # noqa: BLE001 — fall back to the event's own PM2.5
        v = M.pm25_subindex(incident["peak_value"]) if incident.get("pollutant") == "pm25" else 0.0
        return v, M.band(v)


def regulations(tool: Callable, incident: dict, lead: str | None) -> list[dict]:
    hits: list[dict] = []
    for q in (f"{incident.get('pollutant', 'pm25')} 24-hour standard limit", "NAQI category health advisory",
              QUERIES.get(lead or "", "GRAP action")):
        for c in tool("search_regulations", query=q).data["citations"]:
            if c not in hits:
                hits.append(c)
    return hits[:4]


def deterministic_plan(f: dict) -> str:
    inc, hyps, pf, asg, regs = f["incident"], f["hypotheses"], f["portfolio"], f["assignments"], f["regulations"]
    lines = ["## Situation",
             f"{str(inc['pollutant']).upper()} reached {inc['peak_value']:g} in ward {ward_label(inc['ward_id'])} "
             f"(detected {inc['detected_at']}, severity {inc['severity']}). Current NAQI {f['naqi']:g} "
             f"({f['band'].replace('_', ' ')})." + (
                 " Relevant standards and staged measures: " + ", ".join(f"[R{i}]" for i in range(1, len(regs) + 1)) + "."
                 if regs else ""), "", "## Probable sources"]
    for h in hyps:
        lead = "Leading hypothesis" if h["rank"] == 1 else f"Alternative {h['rank']}"
        lines.append(f"- {lead}: {SOURCE_LABEL.get(h['source'], h['source'])}, evidence-weighted contribution "
                     f"{h['contribution_low']:g}–{h['contribution_high']:g} %, {h['strength']} strength.")
    if not hyps:
        lines.append("- No hypothesis met the evidence bar; actions target exposure only.")
    lines += ["", "## Approved actions"]
    acts = catalogue.by_id()
    for a in asg:
        lines.append(f"- {acts[a['action_id']]['name']}: {a['department']}, by {a['deadline']}.")
    sc = pf.get("scenario") or {}
    imm, naqi_after = sc.get("immediate") or {}, sc.get("naqi_after") or {}
    lines += ["", "## Expected outcome"]
    if imm:
        lines.append(f"PM2.5 lower by {imm['low']:g}–{imm['high']:g} µg/m³ while the actions are active; NAQI "
                     f"{naqi_after.get('low', 0):g}–{naqi_after.get('high', 0):g} (planning assumptions, not measured).")
    lines += ["", "## Public advisory", f["alert_en"], "", "## Basis"]
    lines += [f"[R{i}] {r['title']} — {r['url']}" for i, r in enumerate(regs, start=1)] or ["No regulation excerpt found."]
    return "\n".join(lines)


def _plan_ok(md: str, facts: dict, n_regs: int) -> bool:
    allowed = {float(n) for n in numbers_in(json.dumps(facts, ensure_ascii=False))}
    allowed.update({2.5, 10.0})
    if not check_wording(md, sorted(allowed))["ok"]:
        return False
    cited = {int(n) for n in re.findall(r"\[R(\d+)\]", md)}
    return bool(cited) and all(1 <= n <= n_regs for n in cited)


def translate_alert(en: str, fixed: dict, band: str, source: str | None) -> tuple[dict, str]:
    tr, meta = gateway.generate("translate_alert", {"text": en, "glossary": glossary_for(band, source)}, Translation,
                                fallback=lambda _v: {"hi": fixed["hi"], "te": fixed["te"]})
    if meta.get("deterministic"):
        return {"en": en, "hi": fixed["hi"], "te": fixed["te"]}, "template"
    out, used = {"en": en}, []
    for lang in ("hi", "te"):
        if check_translation(en, tr[lang], lang, band):
            out[lang] = fixed[lang]
            used.append(f"{lang}:template")
        else:
            out[lang] = tr[lang]
            used.append(f"{lang}:llm")
    return out, ",".join(used)


def build_report(state: dict, tool: Callable) -> dict:
    """Returns {report, assignments, meta}."""
    inc = state["incident"]
    hyps = (state.get("attribution") or {}).get("hypotheses") or []
    approval = state.get("approval") or {}
    pf = next((p for p in state.get("portfolios") or [] if p["id"] == approval.get("portfolio_id")), {})
    lead = hyps[0]["source"] if hyps else None
    asg = make_assignments(inc, pf)
    naqi, band = current_naqi(inc)
    fixed = compose(inc["ward_id"], naqi, band, lead)
    regs = regulations(tool, inc, lead)
    facts = {"incident": {k: inc.get(k) for k in ("id", "ward_id", "pollutant", "peak_value", "detected_at", "severity")},
             "naqi": naqi, "band": band,
             "hypotheses": [{k: h[k] for k in ("source", "rank", "contribution_low", "contribution_high", "strength")}
                            for h in hyps],
             "portfolio": {k: pf.get(k) for k in ("id", "actions", "total_cost_inr", "scenario")},
             "assignments": asg, "regulations": regs, "alert_en": fixed["en"],
             "approval_note": approval.get("note")}
    md, meta = gateway.generate("report_plan", {**facts, "regulations": [{"ref": f"R{i}", **r} for i, r in
                                                                       enumerate(regs, start=1)]}, Markdown,
                                fallback=lambda _v: {"markdown": deterministic_plan(facts)})
    plan_source = "llm"
    if meta.get("deterministic") or not _plan_ok(md["markdown"], facts, len(regs)):
        if not meta.get("deterministic"):
            gateway.invalidate(meta.get("cache_key"))
        md, plan_source = {"markdown": deterministic_plan(facts)}, "deterministic"
    alerts, alert_source = translate_alert(fixed["en"], fixed, band, lead)
    report = {"id": f"rep_{inc['id'].removeprefix('inc_')}", "incident_id": inc["id"], "markdown": md["markdown"],
              "citations": regs, "alerts": alerts}
    return {"report": report, "assignments": asg,
            "meta": {"plan": plan_source, "alerts": alert_source, "citations": len(regs), "naqi": naqi, "band": band}}
