"""Verifier rules (B4 baseline; B10 tightens): every claim cites existing evidence, every number in text exists in
evidence or engine output, wording is honest. Returns a decision dict; the graph loops back on failure."""
from __future__ import annotations

from ..ai.fallbacks import check_wording, numbers_in

MIN_EVIDENCE = 1


def allowed_numbers(state: dict) -> list[float]:
    nums: set[float] = set()
    for e in state.get("evidence") or []:
        if isinstance(e.get("value"), (int, float)):
            nums.add(float(e["value"]))
        for n in numbers_in(e.get("summary", "")):
            nums.add(float(n))
    for h in (state.get("attribution") or {}).get("hypotheses") or []:
        nums.update({float(h["contribution_low"]), float(h["contribution_high"]), float(h["rank"])})
    nums.update({2.5, 10.0})                 # "PM2.5", "PM10" inside pollutant names
    return sorted(nums)


def verify(state: dict) -> dict:
    hyps = (state.get("attribution") or {}).get("hypotheses") or []
    ids = {e["id"] for e in state.get("evidence") or []}
    problems: list[dict] = []
    if not hyps:
        problems.append({"source": None, "reason": "no_hypothesis"})
    allowed = allowed_numbers(state)
    text_problems = 0
    for h in hyps:
        cited = [i for i in h["evidence_for"] if i in ids]
        if len(cited) < MIN_EVIDENCE:
            problems.append({"source": h["source"], "reason": "insufficient_evidence"})
        unknown = [i for i in h["evidence_for"] + h["evidence_against"] if i not in ids]
        if unknown:
            problems.append({"source": h["source"], "reason": "unknown_evidence_ids", "ids": unknown})
        if h.get("explanation"):
            chk = check_wording(h["explanation"], allowed)
            for p in chk["problems"]:
                problems.append({"source": h["source"], "reason": p["reason"], "sentence": p["sentence"][:200]})
                text_problems += 1
    return {"ok": not problems, "problems": problems, "text_problems": text_problems,
            "checked_claims": len(hyps), "allowed_numbers": len(allowed)}
