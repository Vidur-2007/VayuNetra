"""reporter (B4 baseline; B11 adds assignments, glossary-checked translations and push)."""
from __future__ import annotations

from typing import Callable

from ..ai import gateway
from ..ai.fallbacks import PHRASEBOOK, Markdown

SEVERITY_PHRASE = {"warning": "Air quality is poor. Limit outdoor activity.",
                   "severe": "Air quality is very poor. Avoid outdoor activity.",
                   "critical": "Air quality is severe. Stay indoors and keep windows closed."}


def build_report(state: dict, tool: Callable) -> dict:
    inc = state["incident"]
    hyps = (state.get("attribution") or {}).get("hypotheses") or []
    approval = state.get("approval") or {}
    pf = next((p for p in state.get("portfolios") or [] if p["id"] == approval.get("portfolio_id")), {})
    lead = hyps[0]["source"].replace("_", " ") if hyps else "the probable source"
    regs = tool("search_regulations", query=f"{inc.get('pollutant', 'pm25')} standard {lead} action advisory")
    md, _ = gateway.generate("report_plan", {
        "incident": {k: inc.get(k) for k in ("id", "ward_id", "pollutant", "peak_value", "detected_at", "severity")},
        "hypotheses": [{k: h[k] for k in ("source", "rank", "contribution_low", "contribution_high", "strength")}
                       for h in hyps],
        "portfolio": pf, "assignments": [], "regulations": regs.data["citations"]}, Markdown)
    en = SEVERITY_PHRASE.get(inc.get("severity"), SEVERITY_PHRASE["severe"])
    tr = PHRASEBOOK[en]
    return {"id": f"rep_{inc['id'].removeprefix('inc_')}", "incident_id": inc["id"], "markdown": md["markdown"],
            "citations": regs.data["citations"], "alerts": {"en": en, "hi": tr["hi"], "te": tr["te"]}}
