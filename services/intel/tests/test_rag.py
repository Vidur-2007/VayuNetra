"""B12 RAG: chunking, embedders, index, and 15 questions that must cite the right document (title + URL)."""
import httpx
import numpy as np
import pytest

from vayunetra_intel import rag
from vayunetra_intel.config import get_settings
from vayunetra_intel.tools import call

QUESTIONS = [
    ("What is the 24-hour PM2.5 standard in India?", "naaqs_2009"),
    ("Annual limit for PM10 under the national ambient air quality standards", "naaqs_2009"),
    ("What is the 8-hour carbon monoxide limit?", "naaqs_2009"),
    ("How many days can the 24-hour standard be exceeded?", "naaqs_2009"),
    ("Which NAQI category is 301 to 400?", "naqi"),
    ("What are the PM2.5 breakpoints for the Very Poor AQI category?", "naqi"),
    ("How is the AQI calculated from sub-indices and the dominant pollutant?", "naqi"),
    ("Health effects when air quality is severe", "naqi"),
    ("What does WHO recommend for 24-hour PM2.5?", "who_aqg_2021"),
    ("WHO interim targets for annual PM2.5", "who_aqg_2021"),
    ("Is India's PM2.5 standard stricter than the WHO guideline?", "who_aqg_2021"),
    ("Which GRAP stage applies when AQI is severe plus above 450?", "grap"),
    ("When is construction banned under the graded response action plan?", "grap"),
    ("What is Hyderabad's clean air action plan under NCAP?", "ncap"),
    ("What reduction target does the National Clean Air Programme set for PM10?", "ncap"),
]


def test_corpus_documents_have_title_url_and_bounded_chunks():
    docs = rag.load_corpus()
    assert {d["id"] for d in docs} >= {"naaqs_2009", "naqi", "who_aqg_2021", "grap", "ncap"}
    for d in docs:
        assert d["title"] and d["url"].startswith("https://") and d["chunks"]
        assert all(rag.n_tokens(c["text"]) <= rag.MAX_TOKENS for c in d["chunks"])


def test_long_sections_are_split_at_800_tokens():
    body = "## Big\n" + "\n".join(" ".join(["word"] * 100) for _ in range(20))
    chunks = rag.chunk(body)
    assert len(chunks) >= 3 and all(rag.n_tokens(c["text"]) <= rag.MAX_TOKENS for c in chunks)


def test_hash_embedder_is_deterministic_unit_768():
    e = rag.HashEmbedder()
    a, b = e.embed(["PM2.5 standard"])[0], e.embed(["PM2.5 standard"])[0]
    assert a == b and len(a) == 768 and abs(np.linalg.norm(a) - 1) < 1e-5


def test_index_records_embedder_and_dims():
    idx = rag.load_index()
    assert idx["dims"] == 768 and idx["embedder"] in ("hash-768", f"gemini:{rag.GEMINI_EMBED_MODEL}:768")
    assert all(len(c["embedding"]) == 768 and c["title"] and c["url"] for c in idx["chunks"])


@pytest.mark.parametrize("question,doc", QUESTIONS)
def test_fifteen_questions_cite_the_right_document(question, doc):
    out = call("search_regulations", query=question, k=3)
    assert out.data["hits"], question
    assert out.data["hits"][0]["doc_id"] == doc, [h["doc_id"] for h in out.data["hits"]]
    c = out.data["citations"][0]
    assert c["title"] and c["url"].startswith("https://")
    assert out.evidence[0].kind == "regulation" and c["url"] in out.evidence[0].provenance.lineage


def test_irrelevant_query_returns_nothing():
    assert call("search_regulations", query="zzqx qqwz").data["hits"] == []


def test_gemini_embedder_request_shape(monkeypatch):
    monkeypatch.setattr(get_settings(), "gemini_api_key", "k")
    seen = {}

    def post(url, json=None, headers=None, timeout=None, **kw):
        seen.update(url=url, json=json, headers=headers)
        vals = [{"values": [1.0] + [0.0] * 767} for _ in json["requests"]]
        return httpx.Response(200, request=httpx.Request("POST", url), json={"embeddings": vals})
    monkeypatch.setattr(httpx, "post", post)
    v = rag.GeminiEmbedder().embed(["a", "b"], task="query")
    assert len(v) == 2 and len(v[0]) == 768
    assert seen["json"]["requests"][0]["outputDimensionality"] == 768
    assert seen["json"]["requests"][0]["taskType"] == "RETRIEVAL_QUERY"
    assert "k" not in seen["url"] and seen["headers"]["x-goog-api-key"] == "k"


def test_failed_embedding_falls_back_to_hash(monkeypatch, tmp_path):
    class Broken:
        name = "gemini:x:768"

        def embed(self, *a, **k):
            raise httpx.ConnectError("offline")
    idx = rag.build_index(Broken(), path=tmp_path / "i.json")
    assert idx["embedder"] == "hash-768" and idx["chunks"]
    rag.load_index.cache_clear()
