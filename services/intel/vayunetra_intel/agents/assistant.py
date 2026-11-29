"""Assistant (B16): answers residents' and officials' questions in en/hi/te with the investigation tools.

1. ward: `ward_id`, else a known ward named in the question (English, Hindi or Telugu spelling), else the most
   severe open incident's ward.
2. tools: the LLM (`assistant_tools`) picks from ASSISTANT_TOOLS; names and args are validated. Fallback: keyword
   routing. `incident_hypotheses` reads the latest investigation for the ward (ranked hypotheses + evidence ids).
3. answer: the LLM (`assistant_answer`) writes it in the asked language from the tool results only; accepted only if
   every number is in the tool results and the wording rules hold; else a deterministic answer in that language.
4. citations: every tool result used (id + title), the evidence ids behind hypotheses, regulation title + URL.
"""
from __future__ import annotations

import json
import re

from ..ai import gateway
from ..ai.fallbacks import FALLBACKS, AssistantAnswer, ToolPlan, check_wording, numbers_in
from ..ai.glossary import ADVICE, BAND, SOURCE, ward_label
from ..tools import TOOLS, call

ASSISTANT_TOOLS = {
    "get_naqi": "current NAQI and band for the ward",
    "incident_hypotheses": "why the air got worse: ranked probable sources with evidence for the ward's latest incident",
    "forecast": "PM2.5 forecast for the next 24 h with p10–p90",
    "episode_risk": "probability of a pollution episode in the next 24 h",
    "get_fires": "satellite fires near the ward",
    "get_wind": "recent wind and calm hours",
    "find_hotspots": "current hotspots and the nearest one",
    "search_regulations": "standards, NAQI categories, WHO guidelines, GRAP stages, NCAP",
}
ALIASES = {
    "kukatpally": ["kukatpally", "కూకట్‌పల్లి", "కూకట్పల్లి", "कुकटपल्ली", "kphb"],
    "sanathnagar": ["sanathnagar", "సనత్‌నగర్", "సనత్నగర్", "सनतनगर"],
    "malkajgiri": ["malkajgiri", "మల్కాజ్‌గిరి", "మల్కాజిగిరి", "मलकाजगिरी"],
    "uppal": ["uppal", "ఉప్పల్", "उप्पल"],
}
WARD_NAMES = {"kukatpally": {"hi": "कुकटपल्ली", "te": "కూకట్‌పల్లి"}, "sanathnagar": {"hi": "सनतनगर", "te": "సనత్‌నగర్"},
              "malkajgiri": {"hi": "मलकाजगिरी", "te": "మల్కాజ్‌గిరి"}, "uppal": {"hi": "उप्पल", "te": "ఉప్పల్"}}
TITLES = {"get_naqi": "Current NAQI (VayuNetra data)", "incident_hypotheses": "VayuNetra investigation",
          "forecast": "VayuNetra forecast", "episode_risk": "VayuNetra episode risk", "get_fires": "NASA FIRMS fires",
          "get_wind": "Weather (Open-Meteo)", "find_hotspots": "VayuNetra hotspots"}
OPEN = {"detected", "investigating", "awaiting_approval", "action_assigned", "verifying"}


def resolve_ward(question: str, ward_id: str | None, store) -> dict | None:
    """{ward_id, lat, lng, incident} for the ward the question is about."""
    with store.lock:
        incs = sorted(store.incidents.values(), key=lambda i: i["detected_at"], reverse=True)
    q = question.lower()
    wid = ward_id
    if not wid:
        for w, names in ALIASES.items():
            if any(n.lower() in q for n in names):
                wid = w
                break
    if not wid:
        for inc in incs:
            if ward_label(inc["ward_id"]).lower() in q or inc["ward_id"].lower() in q:
                wid = inc["ward_id"]
                break
    pool = [i for i in incs if i["ward_id"] == wid] if wid else [i for i in incs if i["status"] in OPEN]
    inc = next((i for i in pool if i["status"] in OPEN), pool[0] if pool else None)
    if inc is None and not wid:
        return None
    return {"ward_id": wid or inc["ward_id"], "lat": inc["lat"] if inc else None, "lng": inc["lng"] if inc else None,
            "incident": inc}


def plan_tools(question: str, ward: dict | None) -> tuple[list[str], bool]:
    plan, meta = gateway.generate("assistant_tools", {"question": question, "tools": ASSISTANT_TOOLS,
                                                      "ward_id": (ward or {}).get("ward_id")}, ToolPlan)
    names = [t["name"] for t in plan["tools"] if t["name"] in ASSISTANT_TOOLS]
    if not names:
        names = [t["name"] for t in FALLBACKS["assistant_tools"]({"question": question})["tools"]
                 if t["name"] in ASSISTANT_TOOLS]
    names = list(dict.fromkeys(names))[:4] or ["get_naqi"]
    return names, not meta.get("deterministic")


def _sentences(text: str, limit: int) -> str:
    out = ""
    for sent in re.split(r"(?<=[.;])\s+", text.replace("…", "")):
        if out and len(out) + len(sent) > limit:
            break
        out = f"{out} {sent}".strip()
    return out


def run_tool(name: str, ward: dict | None, question: str, store) -> dict | None:
    wid = (ward or {}).get("ward_id")
    lat, lng = (ward or {}).get("lat"), (ward or {}).get("lng")
    if name == "incident_hypotheses":
        inc = (ward or {}).get("incident")
        if not inc:
            return None
        inv = store.investigations.get(inc.get("investigation_id") or "") or {}
        hyps = inv.get("hypotheses") or []
        if not hyps:
            return {"summary": f"incident {inc['id']} has no verified hypothesis yet", "incident_id": inc["id"]}
        ev = {e["id"]: e for e in inv.get("evidence") or []}
        return {"incident_id": inc["id"], "investigation_id": inv.get("id"),
                "hypotheses": [{k: h[k] for k in ("source", "rank", "contribution_low", "contribution_high",
                                                  "strength", "evidence_for")} for h in hyps],
                "evidence": {i: ev[i]["summary"] for h in hyps[:1] for i in h["evidence_for"] if i in ev},
                "summary": f"leading hypothesis {hyps[0]['source']} ({hyps[0]['contribution_low']:g}–"
                           f"{hyps[0]['contribution_high']:g} %, {hyps[0]['strength']})"}
    if name == "search_regulations":
        out = call(name, query=question, k=2)
        return {"summary": " ".join(_sentences(e.summary, 260) for e in out.evidence[:1]),
                "citations": out.data["citations"]}
    args = {"get_naqi": {"ward_id": wid}, "forecast": {"kind": "ward", "id": wid, "pollutant": "pm25"},
            "episode_risk": {"ward_id": wid}, "get_fires": {"lat": lat, "lng": lng, "radius_km": 25, "hours": 24},
            "get_wind": {"lat": lat, "lng": lng, "hours": 6}, "find_hotspots": {"lat": lat, "lng": lng}}[name]
    if any(v is None for v in args.values()):
        return None
    out = call(name, **args)
    d = {k: v for k, v in out.summary().items() if k in ("summary", "naqi", "peak_p50", "peak_at", "probability",
                                                          "graded_stage", "count", "nearest", "nearest_km",
                                                          "mean_speed_ms", "calm_hours", "evidence")}
    if name == "get_naqi":
        n = out.data["naqi"]
        d = {"summary": out.data["summary"], "value": n["value"], "band": n["band"], "dominant": n["dominant"]}
    if name == "get_fires":
        d["summary"] = out.evidence[0].summary
    if name == "get_wind" and out.evidence:
        d["summary"] = out.evidence[0].summary
    return d


def deterministic_answer(lang: str, ward: dict | None, results: dict) -> str:
    wl = (WARD_NAMES.get(ward["ward_id"], {}).get(lang) or ward_label(ward["ward_id"])) if ward else ""
    parts = []
    n = results.get("get_naqi")
    if n:
        b = BAND[n["band"]][lang]
        parts.append({"en": f"Air quality in {wl} is {b} (NAQI {n['value']:g}) [get_naqi].",
                      "hi": f"{wl} में वायु गुणवत्ता {b} है (NAQI {n['value']:g}) [get_naqi]।",
                      "te": f"{wl}లో గాలి నాణ్యత: {b} (NAQI {n['value']:g}) [get_naqi]."}[lang])
    h = results.get("incident_hypotheses")
    if h and h.get("hypotheses"):
        lead = h["hypotheses"][0]
        src = SOURCE.get(lead["source"], {}).get(lang, lead["source"])
        cites = " ".join(f"[{e}]" for e in lead["evidence_for"][:3])
        parts.append({"en": f"The leading hypothesis is {src}, with an evidence-weighted contribution of "
                            f"{lead['contribution_low']:g}–{lead['contribution_high']:g} % [incident_hypotheses] {cites}.",
                      "hi": f"प्रमुख अनुमान: {src}, साक्ष्य के आधार पर योगदान {lead['contribution_low']:g}–"
                            f"{lead['contribution_high']:g} % [incident_hypotheses] {cites}।",
                      "te": f"ప్రధాన పరికల్పన: {src}, ఆధారాల ప్రకారం వాటా {lead['contribution_low']:g}–"
                            f"{lead['contribution_high']:g} % [incident_hypotheses] {cites}."}[lang])
        if len(h["hypotheses"]) > 1:
            alt = SOURCE.get(h["hypotheses"][1]["source"], {}).get(lang, h["hypotheses"][1]["source"])
            parts.append({"en": f"An alternative probable source is {alt}.", "hi": f"दूसरा संभावित स्रोत: {alt}।",
                          "te": f"మరొక సంభావ్య మూలం: {alt}."}[lang])
    e = results.get("episode_risk")
    if e and e.get("probability") is not None:
        parts.append({"en": f"Episode probability for the next 24 h is {e['probability']:g} [episode_risk].",
                      "hi": f"अगले 24 घंटों में प्रदूषण प्रकरण की संभावना {e['probability']:g} है [episode_risk]।",
                      "te": f"రాబోయే 24 గంటల్లో కాలుష్య ఎపిసోడ్ సంభావ్యత {e['probability']:g} [episode_risk]."}[lang])
    f = results.get("forecast")
    if f and f.get("peak_p50") is not None:
        parts.append({"en": f"PM2.5 is forecast to peak near {f['peak_p50']:g} µg/m³ [forecast].",
                      "hi": f"PM2.5 का पूर्वानुमानित शिखर लगभग {f['peak_p50']:g} µg/m³ है [forecast]।",
                      "te": f"PM2.5 గరిష్ఠంగా సుమారు {f['peak_p50']:g} µg/m³ ఉంటుందని అంచనా [forecast]."}[lang])
    for name in ("get_fires", "get_wind", "find_hotspots", "search_regulations"):
        r = results.get(name)
        if r and r.get("summary") and lang == "en":
            parts.append(f"{r['summary']} [{name}]")
    if n:
        parts.append(ADVICE[n["band"]][lang])
    if not parts:
        return {"en": "I could not find data to answer that right now.",
                "hi": "अभी इसका उत्तर देने के लिए डेटा नहीं मिला।",
                "te": "ప్రస్తుతం దీనికి సమాధానం ఇవ్వడానికి డేటా దొరకలేదు."}[lang]
    return " ".join(parts)


def citations(results: dict) -> list[dict]:
    out = []
    for name, r in results.items():
        if name == "search_regulations":
            out += [{"id": c["url"], "kind": "regulation", "title": c["title"], "url": c["url"]}
                    for c in r.get("citations", [])]
            continue
        out.append({"id": name, "kind": "tool", "title": TITLES.get(name, name)})
        if name == "incident_hypotheses" and r.get("hypotheses"):
            out += [{"id": e, "kind": "evidence", "title": f"Evidence {e} ({r['incident_id']})"}
                    for e in r["hypotheses"][0]["evidence_for"]]
    return out


def answer(question: str, lang: str, ward_id: str | None, store) -> dict:
    ward = resolve_ward(question, ward_id, store)
    names, llm_plan = plan_tools(question, ward)
    if ward and ward.get("incident") and re.search(r"why|cause|source|worse|కారణ|ఎందుకు|क्यों|वजह", question, re.I):
        names = list(dict.fromkeys(["incident_hypotheses", "get_naqi"] + names))[:4]
    results = {}
    for n in names:
        try:
            r = run_tool(n, ward, question, store)
        except Exception:          # noqa: BLE001 — one failing tool does not sink the answer
            r = None
        if r:
            results[n] = r
    text, meta = gateway.generate("assistant_answer", {"question": question, "lang": lang, "tool_results": results},
                                  AssistantAnswer, fallback=lambda _v: {"answer": deterministic_answer(lang, ward, results),
                                                                        "citations": list(results)})
    allowed = sorted({float(x) for x in numbers_in(json.dumps(results, ensure_ascii=False))} | {2.5, 10.0, 24.0})
    source = "llm"
    if meta.get("deterministic") or not check_wording(text["answer"], allowed)["ok"] or \
            (lang != "en" and not re.search(r"[ऀ-ॿఀ-౿]", text["answer"])):
        if not meta.get("deterministic"):
            gateway.invalidate(meta.get("cache_key"))
        text, source = {"answer": deterministic_answer(lang, ward, results)}, "deterministic"
    return {"answer": text["answer"], "citations": citations(results), "tools_used": list(results),
            "ward_id": (ward or {}).get("ward_id"), "answer_source": source, "tool_plan_llm": llm_plan}
