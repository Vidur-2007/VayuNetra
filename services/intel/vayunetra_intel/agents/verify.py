"""Verifier rules (B10).

1. Evidence: a hypothesis needs ≥ 2 independent evidence kinds among its cited, existing evidence ids
   (e.g. pollutant_ratio + timing). Fewer → the hypothesis is REJECTED (removed, listed in the decision).
2. Numbers: every number written in an explanation must appear in the evidence (values or summaries) or be an
   engine output of that hypothesis (its contribution range / rank). Otherwise → unsupported_number.
3. Wording: no certainty ("caused by", "proves"), no "source apportionment", no named facility — checked
   deterministically, and also by the LLM `verifier_wording` task when a provider is available.

The graph loops back (wider search, at most twice) when the result is insufficient: the leading hypothesis was
rejected, nothing survived, or any text problem was found. Rejected alternatives alone do not force a loop.
"""
from __future__ import annotations

from ..ai import gateway
from ..ai.fallbacks import WordingCheck, check_wording, numbers_in

MIN_KINDS = 2
LLM_REASONS = {"certainty", "apportionment", "named_entity"}


def allowed_numbers(state: dict, hyp: dict | None = None) -> list[float]:
    nums: set[float] = set()
    for e in state.get("evidence") or []:
        if isinstance(e.get("value"), (int, float)):
            nums.add(float(e["value"]))
        for n in numbers_in(e.get("summary", "")):
            nums.add(float(n))
    hyps = [hyp] if hyp else (state.get("attribution") or {}).get("hypotheses") or []
    for h in hyps:
        nums.update({float(h["contribution_low"]), float(h["contribution_high"]), float(h["rank"])})
    nums.update({2.5, 10.0})                 # "PM2.5", "PM10" inside pollutant names
    return sorted(nums)


def evidence_kinds(h: dict, by_id: dict[str, dict]) -> list[str]:
    return sorted({by_id[i]["kind"] for i in h["evidence_for"] if i in by_id})


def verify(state: dict, use_llm: bool = True) -> dict:
    hyps = (state.get("attribution") or {}).get("hypotheses") or []
    by_id = {e["id"]: e for e in state.get("evidence") or []}
    problems: list[dict] = []
    kept, rejected = [], []
    for h in hyps:
        unknown = [i for i in h["evidence_for"] + h["evidence_against"] if i not in by_id]
        if unknown:
            problems.append({"source": h["source"], "reason": "unknown_evidence_ids", "ids": unknown})
        kinds = evidence_kinds(h, by_id)
        if len(kinds) < MIN_KINDS:
            rejected.append({"source": h["source"], "rank": h["rank"], "kinds": kinds,
                             "reason": f"fewer than {MIN_KINDS} independent evidence kinds"})
        else:
            kept.append(h)

    text_problems = 0
    for h in kept:
        if not h.get("explanation"):
            continue
        for p in check_wording(h["explanation"], allowed_numbers(state, h))["problems"]:
            problems.append({"source": h["source"], "reason": p["reason"], "sentence": p["sentence"][:200]})
            text_problems += 1
    if use_llm and kept and any(h.get("explanation") for h in kept):
        text = "\n".join(h.get("explanation") or "" for h in kept)
        res, meta = gateway.generate("verifier_wording", {"text": text, "numbers": allowed_numbers(state)},
                                     WordingCheck)
        if not meta.get("deterministic"):
            for p in res.get("problems", []):
                if p["reason"] in LLM_REASONS and not any(q.get("sentence") == p["sentence"][:200] for q in problems):
                    problems.append({"source": None, "reason": p["reason"], "sentence": p["sentence"][:200],
                                     "by": "llm"})
                    text_problems += 1

    leading_rejected = bool(hyps) and hyps[0]["source"] in {r["source"] for r in rejected}
    insufficient = not kept or leading_rejected
    if not hyps:
        problems.append({"source": None, "reason": "no_hypothesis"})
    elif insufficient:
        problems.append({"source": hyps[0]["source"] if leading_rejected else None, "reason": "insufficient_evidence"})
    kept = [{**h, "rank": i} for i, h in enumerate(kept, start=1)]
    unknown_ids = any(p["reason"] == "unknown_evidence_ids" for p in problems)
    return {"ok": not problems and not rejected,
            "sufficient": not insufficient and text_problems == 0 and not unknown_ids,
            "problems": problems, "rejected": rejected, "kept": [h["source"] for h in kept], "hypotheses": kept,
            "text_problems": text_problems, "checked_claims": len(hyps), "min_kinds": MIN_KINDS}
