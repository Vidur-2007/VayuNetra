"""search_regulations: keyword search over curated excerpts in data/regulations (B12 replaces with pgvector RAG)."""
from __future__ import annotations

import json
import re
from functools import lru_cache

from ..config import DATA_DIR
from .base import ToolOutput, evidence, now_iso, tool


@lru_cache
def excerpts() -> list[dict]:
    return json.loads((DATA_DIR / "regulations" / "excerpts.json").read_text(encoding="utf-8"))["excerpts"]


def _tokens(s: str) -> set[str]:
    s = s.lower().replace("pm2.5", "pm25").replace("pm 2.5", "pm25")
    return set(re.findall(r"[a-z0-9_]+", s))


@tool("search_regulations", "Search Indian air-quality standards, NAQI, WHO guidelines, GRAP and NCAP excerpts; "
                            "every hit carries its title and URL.")
def search_regulations(query: str, k: int = 3) -> ToolOutput:
    q = _tokens(query)
    scored = []
    for e in excerpts():
        tags = set(e["tags"])
        score = 2 * len(q & tags) + len(q & _tokens(e["text"]))
        if score:
            scored.append((score, e))
    hits = [e for _, e in sorted(scored, key=lambda x: (-x[0], x[1]["id"]))[:k]]
    ev = [evidence(f"ev_reg_{e['id']}", "regulation", e["text"],
                   {"origin": "observed", "provider": "regulations", "is_simulated": False, "generated_at": now_iso(),
                    "resolution": "city", "lineage": [e["url"]]})
          for e in hits]
    return ToolOutput({"query": query, "hits": [{"id": e["id"], "title": e["title"], "url": e["url"]} for e in hits],
                       "citations": [{"title": e["title"], "url": e["url"]} for e in hits]}, ev)
