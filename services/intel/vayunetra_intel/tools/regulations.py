"""search_regulations: RAG over data/regulations (B12). Every hit carries its document title and URL."""
from __future__ import annotations

from .. import rag
from .base import ToolOutput, evidence, now_iso, tool


@tool("search_regulations", "Search Indian air-quality standards (NAAQS), the NAQI, WHO 2021 guidelines, GRAP stages "
                            "and NCAP city plans; every hit carries its title and URL.")
def search_regulations(query: str, k: int = 3) -> ToolOutput:
    hits = rag.search(query, k)
    ev = [evidence(f"ev_reg_{h.id.replace('#', '_')}", "regulation",
                   (h.text if len(h.text) <= 400 else h.text[:397].rsplit(" ", 1)[0] + "…"),
                   {"origin": "observed", "provider": "regulations", "is_simulated": False, "generated_at": now_iso(),
                    "resolution": "city", "lineage": [h.url, h.title]})
          for h in hits]
    citations = []
    for h in hits:
        c = {"title": h.title, "url": h.url}
        if c not in citations:
            citations.append(c)
    return ToolOutput({"query": query, "embedder": rag.load_index()["embedder"],
                       "hits": [{"id": h.id, "doc_id": h.doc_id, "title": h.title, "url": h.url, "section": h.section,
                                 "score": h.score} for h in hits],
                       "citations": citations}, ev)
