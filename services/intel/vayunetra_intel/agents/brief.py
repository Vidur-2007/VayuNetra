"""Daily brief (B15): one cited page for the city environment cell, built from live state.

Facts (all engine/port values): open incidents with leading hypotheses, the worst ward NAQI among them, hotspots,
episode risk, actions under way, the latest verification. The LLM (`daily_brief`) may write the page, accepted
only if every number it writes is in the facts and every [Sn] exists; otherwise the deterministic page is used.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from .. import ports
from ..ai import gateway
from ..ai.fallbacks import SOURCE_LABEL, Markdown, check_wording, numbers_in
from ..ai.glossary import compose, ward_label
from ..engines import mitigation as M
from ..tools import call

OPEN = {"detected", "investigating", "awaiting_approval", "action_assigned", "verifying"}


def _naqi(ward_id: str, fallback_pm25: float | None) -> tuple[float, str]:
    try:
        n = ports.naqi_now(ward_id)
        return float(n.value), n.band
    except Exception:              # noqa: BLE001
        v = M.pm25_subindex(fallback_pm25 or 0)
        return v, M.band(v)


def facts(store) -> dict:
    with store.lock:
        incs = sorted([dict(i) for i in store.incidents.values() if i["status"] in OPEN],
                      key=lambda i: (-{"critical": 3, "severe": 2, "warning": 1}[i["severity"]], i["detected_at"]))
    rows = []
    for inc in incs[:5]:
        inv = store.investigations.get(inc.get("investigation_id") or "") or {}
        lead = (inv.get("hypotheses") or [None])[0]
        naqi, band = _naqi(inc["ward_id"], inc["peak_value"] if inc["pollutant"] == "pm25" else None)
        ep = None
        try:
            e = ports.episode(inc["ward_id"])
            ep = {"probability": e.probability, "graded_stage": e.graded_stage} if e else None
        except Exception:          # noqa: BLE001
            pass
        rows.append({"incident_id": inc["id"], "ward": ward_label(inc["ward_id"]), "ward_id": inc["ward_id"],
                     "status": inc["status"], "severity": inc["severity"], "naqi": naqi, "band": band,
                     "leading": ({"source": lead["source"], "low": lead["contribution_low"],
                                  "high": lead["contribution_high"], "strength": lead["strength"]} if lead else None),
                     "episode": ep})
    try:
        hs = ports.hotspots()
        hotspots = {"count": len(hs), "worst_peak_pm25": max((h.peak_pm25 for h in hs), default=None)}
    except Exception:              # noqa: BLE001
        hotspots = {"count": None, "worst_peak_pm25": None}
    with store.lock:
        acting = [a for a in store.assignments if a["status"] != "done" and
                  store.incidents.get(a["incident_id"], {}).get("status") in OPEN]
        ver = [{"incident_id": k, "effect": v["effect"], "ci_low": v["ci_low"], "ci_high": v["ci_high"],
                "control_ward": v.get("control_ward")} for k, v in store.verifications.items()]
    return {"date": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "incidents": rows, "hotspots": hotspots,
            "actions_under_way": len(acting), "departments": sorted({a["department"] for a in acting}),
            "verifications": ver[-1:]}


def deterministic_brief(f: dict, sources: list[dict]) -> str:
    lines = [f"# Hyderabad air brief — {f['date']}", ""]
    if f["incidents"]:
        w = max(f["incidents"], key=lambda r: r["naqi"])
        lines.append(f"- Worst ward with an open incident: {w['ward']}, NAQI {w['naqi']:g} "
                     f"({w['band'].replace('_', ' ')}) [S1].")
        for r in f["incidents"]:
            lead = r["leading"]
            text = (f"leading hypothesis {SOURCE_LABEL.get(lead['source'], lead['source'])} "
                    f"({lead['low']:g}–{lead['high']:g} %, {lead['strength']})" if lead else "no hypothesis yet")
            ep = r["episode"]
            eps = f"; episode probability {ep['probability']:g}" + (f", graded stage {ep['graded_stage']}"
                                                                  if ep.get("graded_stage") else "") if ep else ""
            lines.append(f"- {r['ward']}: {r['status'].replace('_', ' ')}, {text}{eps}.")
    else:
        lines.append("- No open incidents.")
    hs = f["hotspots"]
    if hs["count"] is not None:
        lines.append(f"- Hotspots: {hs['count']}" + (f", worst peak PM2.5 {hs['worst_peak_pm25']:g} µg/m³."
                                                     if hs["worst_peak_pm25"] is not None else "."))
    if f["actions_under_way"]:
        lines.append(f"- Actions under way: {f['actions_under_way']} ({', '.join(f['departments'])}).")
    for v in f["verifications"]:
        lines.append(f"- Latest verification: change {v['effect']:g} µg/m³ (95 % interval {v['ci_low']:g} to "
                     f"{v['ci_high']:g})" + (f" against {ward_label(v['control_ward'])}." if v.get("control_ward") else "."))
    lines += ["", "Standards: " + "; ".join(f"[S{i}] {s['title']} — {s['url']}" for i, s in enumerate(sources, start=1))]
    return "\n".join(lines)


def build_brief(store) -> dict:
    f = facts(store)
    sources = []
    for q in ("NAQI category health advisory", "pm25 24-hour standard limit"):
        for c in call("search_regulations", query=q, k=2).data["citations"]:
            if c not in sources:
                sources.append(c)
    md, meta = gateway.generate("daily_brief", {"facts": f, "sources": [{"ref": f"S{i}", **s} for i, s in
                                                                     enumerate(sources, start=1)]}, Markdown,
                                fallback=lambda _v: {"markdown": deterministic_brief(f, sources)})
    allowed = sorted({float(n) for n in numbers_in(json.dumps(f, ensure_ascii=False))} | {2.5, 10.0, 95.0})
    cited = {int(n) for n in re.findall(r"\[S(\d+)\]", md["markdown"])}
    if meta.get("deterministic") or not check_wording(md["markdown"], allowed)["ok"] or \
            not cited or not all(1 <= n <= len(sources) for n in cited):
        if not meta.get("deterministic"):
            gateway.invalidate(meta.get("cache_key"))
        md = {"markdown": deterministic_brief(f, sources)}
    worst = max(f["incidents"], key=lambda r: r["naqi"]) if f["incidents"] else None
    alerts = compose(worst["ward_id"], worst["naqi"], worst["band"], (worst["leading"] or {}).get("source")) if worst \
        else {"en": "No open air-quality incidents today.", "hi": "आज वायु गुणवत्ता की कोई खुली घटना नहीं।",
              "te": "ఈ రోజు గాలి నాణ్యతకు సంబంధించిన తెరిచి ఉన్న సంఘటనలు లేవు."}
    return {"id": f"brief_{f['date'].replace('-', '')}", "incident_id": worst["incident_id"] if worst else "none",
            "markdown": md["markdown"], "citations": sources, "alerts": alerts}
