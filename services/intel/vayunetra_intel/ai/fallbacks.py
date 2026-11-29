"""Response schemas for every gateway task and a deterministic fallback for each (master §6.2).

A fallback receives the same variables as the prompt and returns a dict matching the task schema. They never
invent numbers: they only copy values from their inputs, so the demo runs end to end with both LLMs off.
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field

# ---------- task response schemas
AGENTS = ["data_agent", "sensor_validation", "weather_transport", "source_attribution", "forecast_agent",
          "mitigation_agent", "verifier", "reporter"]


class SupervisorPlan(BaseModel):
    next: list[str]
    reason: str


class Explanation(BaseModel):
    source: str
    text: str


class Explanations(BaseModel):
    explanations: list[Explanation]


class WordingProblem(BaseModel):
    sentence: str
    reason: Literal["certainty", "apportionment", "named_entity", "unsupported_number"]


class WordingCheck(BaseModel):
    ok: bool
    problems: list[WordingProblem] = Field(default_factory=list)


class Translation(BaseModel):
    hi: str
    te: str


class Markdown(BaseModel):
    markdown: str


class ToolCall(BaseModel):
    name: str
    args: dict[str, Any] = Field(default_factory=dict)


class ToolPlan(BaseModel):
    tools: list[ToolCall]


class AssistantAnswer(BaseModel):
    answer: str
    citations: list[str] = Field(default_factory=list)


class VisionResult(BaseModel):
    label: str
    confidence: float = Field(ge=0, le=1)


TASK_SCHEMAS: dict[str, type[BaseModel]] = {
    "supervisor_plan": SupervisorPlan,
    "explain_hypothesis": Explanations,
    "verifier_wording": WordingCheck,
    "translate_alert": Translation,
    "report_plan": Markdown,
    "daily_brief": Markdown,
    "assistant_tools": ToolPlan,
    "assistant_answer": AssistantAnswer,
    "vision_label": VisionResult,
}


def _load(v: Any) -> Any:
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return v
    return v


def _list(v: Any) -> list:
    v = _load(v)
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def _dict(v: Any) -> dict:
    v = _load(v)
    return v if isinstance(v, dict) else {}


SOURCE_LABEL = {
    "traffic": "traffic", "construction_dust": "construction dust", "industry": "industry",
    "waste_burning": "waste burning", "biomass_burning": "biomass burning", "road_dust": "road dust",
    "natural_dust": "natural dust", "regional_transport": "regional transport", "household": "household fuel",
    "other": "other combustion such as festival fireworks",
}


# ---------- fallbacks
def _fmt(x: Any) -> str:
    return f"{x:g}" if isinstance(x, (int, float)) else str(x)


def _supervisor(v: dict) -> dict:
    done = set(_load(v.get("completed")) or [])
    order = [["data_agent"], ["sensor_validation"], ["weather_transport", "source_attribution", "forecast_agent"],
             ["mitigation_agent"], ["verifier"], ["reporter"]]
    for stage in order:
        todo = [a for a in stage if a not in done]
        if todo:
            return {"next": todo, "reason": "Fixed investigation order (deterministic plan)."}
    return {"next": [], "reason": "All agents have run."}


def _explain(v: dict) -> dict:
    hyps = _list(v.get("hypotheses"))
    out = []
    for h in hyps:
        src = h.get("source", "other")
        label = SOURCE_LABEL.get(src, src)
        lead = "Leading hypothesis" if h.get("rank") == 1 else "Alternative"
        cites = " ".join(f"[{e}]" for e in h.get("evidence_for", [])[:4])
        against = h.get("evidence_against", [])
        text = (f"{lead}: {label} is a probable source, with an evidence-weighted contribution of "
                f"{_fmt(h.get('contribution_low'))}–{_fmt(h.get('contribution_high'))} % and {h.get('strength')} strength. "
                f"Evidence suggests this from {cites or 'limited evidence'}")
        text += f"; evidence against: {' '.join(f'[{e}]' for e in against[:3])}." if against else "."
        out.append({"source": src, "text": text})
    return {"explanations": out}


_CERTAINTY = re.compile(r"\b(caused by|definitely|proves?|proven|certainly|undoubtedly|is the cause)\b", re.I)
_APPORTION = re.compile(r"\bsource apportionment\b", re.I)
_NAMED = re.compile(r"\b[A-Z][\w&.]*(?:\s+[A-Z][\w&.]*)*\s+(?:Ltd|Limited|Pvt|Industries|Factory|Plant|Mills|Corp(?:oration)?)\b")
_NUM = re.compile(r"(?<![\w\[])-?\d+(?:\.\d+)?")


def numbers_in(text: str) -> list[str]:
    """Numbers written in text, ignoring citation ids like [ev_12] and ordinals inside words."""
    return _NUM.findall(re.sub(r"\[[^\]]*\]", " ", text or ""))


def _same_number(a: str, allowed: set[float]) -> bool:
    try:
        x = float(a)
    except ValueError:
        return True
    return any(abs(x - y) <= max(1e-6, abs(y) * 1e-3) for y in allowed)


def check_wording(text: str, allowed_numbers: list[float] | None) -> dict:
    """Deterministic wording + numbers check (also used by the verifier agent, B10)."""
    allowed = {float(n) for n in (allowed_numbers or [])}
    problems = []
    for sentence in [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text or "") if s.strip()]:
        if _CERTAINTY.search(sentence):
            problems.append({"sentence": sentence, "reason": "certainty"})
        elif _APPORTION.search(sentence):
            problems.append({"sentence": sentence, "reason": "apportionment"})
        elif _NAMED.search(sentence):
            problems.append({"sentence": sentence, "reason": "named_entity"})
        elif allowed_numbers is not None and any(not _same_number(n, allowed) for n in numbers_in(sentence)):
            problems.append({"sentence": sentence, "reason": "unsupported_number"})
    return {"ok": not problems, "problems": problems}


def _verifier(v: dict) -> dict:
    nums = _load(v.get("numbers"))
    return check_wording(v.get("text", ""), nums if isinstance(nums, list) else None)


# Fixed phrasebook for system alert templates (works offline). B11 extends this and the glossary check.
PHRASEBOOK: dict[str, dict[str, str]] = {
    "Air quality is poor. Limit outdoor activity.": {
        "hi": "वायु गुणवत्ता खराब है। बाहर की गतिविधि सीमित करें।",
        "te": "గాలి నాణ్యత పేలవంగా ఉంది. బయటి కార్యకలాపాలను తగ్గించండి.",
    },
    "Air quality is very poor. Avoid outdoor activity.": {
        "hi": "वायु गुणवत्ता बहुत खराब है। बाहर की गतिविधि से बचें।",
        "te": "గాలి నాణ్యత చాలా పేలవంగా ఉంది. బయటి కార్యకలాపాలను నివారించండి.",
    },
    "Air quality is severe. Stay indoors and keep windows closed.": {
        "hi": "वायु गुणवत्ता गंभीर है। घर के अंदर रहें और खिड़कियाँ बंद रखें।",
        "te": "గాలి నాణ్యత తీవ్రంగా ఉంది. ఇంట్లోనే ఉండండి, కిటికీలు మూసి ఉంచండి.",
    },
    "Schools should move outdoor activities indoors today.": {
        "hi": "स्कूल आज बाहरी गतिविधियाँ अंदर करें।",
        "te": "పాఠశాలలు ఈ రోజు బయటి కార్యకలాపాలను లోపల నిర్వహించాలి.",
    },
}


def _translate(v: dict) -> dict:
    text = (v.get("text") or "").strip()
    hit = PHRASEBOOK.get(text)
    if hit:
        return dict(hit)
    return {"hi": text, "te": text}     # honest fallback: English text, flagged via meta.deterministic


def _report(v: dict) -> dict:
    inc = _dict(v.get("incident"))
    hyps = _list(v.get("hypotheses"))
    port = _dict(v.get("portfolio"))
    asg = _list(v.get("assignments"))
    regs = _list(v.get("regulations"))
    lines = ["## Situation",
             f"{str(inc.get('pollutant', 'pm25')).upper()} reached {inc.get('peak_value')} in ward {inc.get('ward_id')} "
             f"(detected {inc.get('detected_at')}, severity {inc.get('severity')}).", "", "## Probable sources"]
    for h in hyps:
        lead = "Leading hypothesis" if h.get("rank") == 1 else f"Alternative {h.get('rank')}"
        lines.append(f"- {lead}: {SOURCE_LABEL.get(h.get('source'), h.get('source'))} — evidence-weighted "
                     f"contribution {h.get('contribution_low')}–{h.get('contribution_high')} %, strength {h.get('strength')}.")
    lines += ["", "## Approved actions"]
    for a in asg:
        lines.append(f"- {a.get('action_id')} — {a.get('department')}, deadline {a.get('deadline')}")
    sc = port.get("scenario") if isinstance(port.get("scenario"), dict) else {}
    imm = sc.get("immediate") if isinstance(sc.get("immediate"), dict) else {}
    lines += ["", "## Expected outcome",
              f"PM2.5 reduction of {imm.get('low')}–{imm.get('high')} µg/m³ (range from assumptions)."
              if imm else "Range not available.",
              "", "## Public advisory", "Residents are advised to limit outdoor activity until levels fall.",
              "", "## Basis"]
    lines += [f"[R{i + 1}] {r.get('title')}" for i, r in enumerate(regs)] or ["No regulation excerpts available."]
    return {"markdown": "\n".join(lines)}


def _brief(v: dict) -> dict:
    facts = _load(v.get("facts")) or {}
    srcs = _list(v.get("sources"))
    lines = ["# Hyderabad air brief"]
    if isinstance(facts, dict):
        lines += [f"- {k.replace('_', ' ')}: {val}" for k, val in facts.items()]
    elif isinstance(facts, list):
        lines += [f"- {f}" for f in facts]
    elif facts:
        lines.append(f"- {facts}")
    lines += ["", "Sources: " + "; ".join(f"[S{i + 1}] {s.get('title')}" for i, s in enumerate(srcs))] if srcs else []
    return {"markdown": "\n".join(lines)}


_ROUTES = [
    (re.compile(r"\bwhy\b|cause|source|reason|కారణ|क्यों|वजह", re.I), ["get_naqi", "incident_hypotheses"]),
    (re.compile(r"forecast|tomorrow|next|later|will|coming|episode|expected|రేపు|రాబోయే|कल|आने वाले", re.I),
     ["forecast", "episode_risk"]),
    (re.compile(r"fire|burn|smoke|మంట|आग", re.I), ["get_fires"]),
    (re.compile(r"rule|regulation|law|standard|limit|naaqs|grap|who", re.I), ["search_regulations"]),
]


def _tools(v: dict) -> dict:
    q = v.get("question") or ""
    names: list[str] = []
    for rx, tools in _ROUTES:
        if rx.search(q):
            names += [t for t in tools if t not in names]
    names = names or ["get_naqi"]
    ward = v.get("ward_id")
    args = {"ward_id": ward} if ward and ward != "null" else {}
    return {"tools": [{"name": n, "args": args} for n in names]}


def _answer(v: dict) -> dict:
    results = _dict(v.get("tool_results"))
    if not results:
        return {"answer": "I could not find data to answer that right now.", "citations": []}
    parts, cites = [], []
    for name, res in results.items():
        summary = res.get("summary") if isinstance(res, dict) else None
        if summary:
            parts.append(f"{summary} [{name}]")
            cites.append(name)
    return {"answer": " ".join(parts) or "Here is the latest data I found.", "citations": cites}


def _vision(_: dict) -> dict:
    return {"label": "unclear", "confidence": 0.0}


FALLBACKS: dict[str, Callable[[dict], dict]] = {
    "supervisor_plan": _supervisor,
    "explain_hypothesis": _explain,
    "verifier_wording": _verifier,
    "translate_alert": _translate,
    "report_plan": _report,
    "daily_brief": _brief,
    "assistant_tools": _tools,
    "assistant_answer": _answer,
    "vision_label": _vision,
}
