"""RAG over Indian and WHO air-quality regulations (B12).

Corpus   data/regulations/corpus/*.md (front matter: id, title, url, keywords, kind) + any PDFs fetched by
         scripts/fetch_regulations.py (data/regulations/pdf_text/*.md). Every chunk keeps its title and URL.
Chunks   by section, at most 800 tokens (≈ words × 1.3), split on paragraphs beyond that.
Vectors  Gemini embeddings (gemini-embedding-001, 768-d) when GEMINI_API_KEY is set; otherwise a deterministic
         768-d hashed bag-of-words embedder (labelled `hash-768`). The index records which one built it; queries
         always use the same embedder.
Store    data/regulations/index.json (offline) and the doc_chunks table: pgvector cosine (`<=>`) on Postgres.
Search   hybrid: 0.6 × cosine + 0.4 × normalised BM25, so exact terms (PM2.5, GRAP, stage) are never lost.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import httpx
import numpy as np

from ..config import DATA_DIR, get_settings

log = logging.getLogger("vayunetra.intel.rag")
REG_DIR = DATA_DIR / "regulations"
CORPUS_DIRS = [REG_DIR / "corpus", REG_DIR / "pdf_text"]
INDEX_PATH = REG_DIR / "index.json"
DIMS = 768
MAX_TOKENS = 800
GEMINI_EMBED_MODEL = "gemini-embedding-001"
_TOKEN = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")
STOP = set("the a an of and or to in on for is are be by as at with from that this it its not their than".split())


def tokens(text: str) -> list[str]:
    t = text.lower().replace("pm2.5", "pm25").replace("pm 2.5", "pm25").replace("µg/m³", "ugm3")
    return [w for w in _TOKEN.findall(t) if w not in STOP]


def n_tokens(text: str) -> int:
    return int(len(text.split()) * 1.3) + 1


# ---------- corpus + chunking
def _front_matter(text: str) -> tuple[dict, str]:
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        return {}, text
    meta = dict(line.split(": ", 1) for line in m.group(1).splitlines() if ": " in line)
    return meta, m.group(2)


def load_corpus() -> list[dict]:
    """[{id, title, url, kind, chunks: [{section, text}]}]"""
    docs = []
    for d in CORPUS_DIRS:
        for path in sorted(d.glob("*.md")) if d.exists() else []:
            meta, body = _front_matter(path.read_text(encoding="utf-8"))
            if not {"id", "title", "url"} <= set(meta):
                log.warning("skipping %s: missing front matter", path.name)
                continue
            docs.append({**meta, "chunks": chunk(body)})
    return docs


def chunk(body: str) -> list[dict]:
    out = []
    for sec in re.split(r"\n(?=## )", body.strip()):
        lines = sec.strip().splitlines()
        if not lines:
            continue
        heading = lines[0].lstrip("# ").strip() if lines[0].startswith("#") else ""
        text = "\n".join(lines[1:] if heading else lines).strip()
        if not text:
            continue
        buf: list[str] = []
        for para in re.split(r"\n\s*\n|\n", text):
            if buf and n_tokens(" ".join(buf + [para])) > MAX_TOKENS:
                out.append({"section": heading, "text": " ".join(buf)})
                buf = []
            buf.append(para.strip())
        if buf:
            out.append({"section": heading, "text": " ".join(buf)})
    return out


# ---------- embedders
class HashEmbedder:
    """Deterministic 768-d hashed unigrams + bigrams, log-tf, L2-normalised. Offline fallback, honest label."""
    name = "hash-768"

    def embed(self, texts: list[str], task: str = "document") -> list[list[float]]:
        out = []
        for t in texts:
            v = np.zeros(DIMS)
            toks = tokens(t)
            grams = toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]
            for g, c in _counts(grams).items():
                h = int(hashlib.md5(g.encode()).hexdigest()[:8], 16)
                v[h % DIMS] += (1 if (h >> 9) & 1 else -1) * (1 + math.log(c))
            n = np.linalg.norm(v)
            out.append((v / n if n else v).round(6).tolist())
        return out


def _counts(xs):
    d: dict[str, int] = {}
    for x in xs:
        d[x] = d.get(x, 0) + 1
    return d


class GeminiEmbedder:
    name = f"gemini:{GEMINI_EMBED_MODEL}:{DIMS}"
    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents"

    def embed(self, texts: list[str], task: str = "document") -> list[list[float]]:
        s = get_settings()
        out: list[list[float]] = []
        for i in range(0, len(texts), 50):
            reqs = [{"model": f"models/{GEMINI_EMBED_MODEL}", "content": {"parts": [{"text": t}]},
                     "taskType": "RETRIEVAL_QUERY" if task == "query" else "RETRIEVAL_DOCUMENT",
                     "outputDimensionality": DIMS} for t in texts[i:i + 50]]
            r = httpx.post(self.URL.format(model=GEMINI_EMBED_MODEL), headers={"x-goog-api-key": s.gemini_api_key},
                           json={"requests": reqs}, timeout=30)
            r.raise_for_status()
            for e in r.json()["embeddings"]:
                v = np.array(e["values"], dtype=float)
                out.append((v / (np.linalg.norm(v) or 1)).round(6).tolist())
        return out


def embedder_for(name: str | None = None):
    if name == HashEmbedder.name:
        return HashEmbedder()
    if name and name.startswith("gemini:"):
        return GeminiEmbedder()
    s = get_settings()
    return GeminiEmbedder() if s.gemini_api_key and not s.force_fail_gemini else HashEmbedder()


# ---------- index
def _retrieval_text(r: dict) -> str:
    """What is matched: title, document keywords (front matter), section heading, text. Only `text` is shown."""
    return f"{r['title']}. {r.get('keywords', '')}. {r['section']}. {r['text']}"


def build_index(embedder=None, path: Path = INDEX_PATH) -> dict:
    emb = embedder or embedder_for()
    rows = []
    for d in load_corpus():
        for i, c in enumerate(d["chunks"]):
            rows.append({"id": f"{d['id']}#{i}", "doc_id": d["id"], "title": d["title"], "url": d["url"],
                         "kind": d.get("kind", ""), "keywords": d.get("keywords", ""), "section": c["section"],
                         "text": c["text"], "tokens": n_tokens(c["text"])})
    try:
        vecs = emb.embed([_retrieval_text(r) for r in rows])
    except Exception as e:          # noqa: BLE001 — no network/key: offline embedder
        log.warning("embedding with %s failed (%s); using hash-768", emb.name, type(e).__name__)
        emb = HashEmbedder()
        vecs = emb.embed([_retrieval_text(r) for r in rows])
    for r, v in zip(rows, vecs):
        r["embedding"] = v
    index = {"embedder": emb.name, "dims": DIMS, "max_tokens": MAX_TOKENS, "chunks": rows}
    path.write_text(json.dumps(index, ensure_ascii=False) + "\n", encoding="utf-8")
    load_index.cache_clear()
    return index


@lru_cache
def load_index() -> dict:
    if not INDEX_PATH.exists():
        return build_index(HashEmbedder())
    return json.loads(INDEX_PATH.read_text(encoding="utf-8"))


def store_chunks(index: dict | None = None) -> int:
    """Write chunks to doc_chunks (pgvector on Postgres). Returns rows written; 0 on SQLite/no DB."""
    from sqlalchemy import text as sql
    from ..db import engine
    index = index or load_index()
    eng = engine()
    if eng.dialect.name != "postgresql":
        return 0
    with eng.begin() as c:
        for i, r in enumerate(index["chunks"]):
            c.execute(sql("insert into doc_chunks (doc_title, doc_url, chunk_index, content, tokens, embedding) "
                          "values (:t, :u, :i, :c, :n, cast(:e as vector)) on conflict (doc_url, chunk_index) do update "
                          "set content = excluded.content, embedding = excluded.embedding, tokens = excluded.tokens"),
                      {"t": r["title"], "u": r["url"], "i": i, "c": r["text"], "n": r["tokens"],
                       "e": "[" + ",".join(f"{x:.6f}" for x in r["embedding"]) + "]"})
    return len(index["chunks"])


# ---------- search
@dataclass
class Hit:
    id: str
    doc_id: str
    title: str
    url: str
    section: str
    text: str
    score: float


def _bm25(query: list[str], docs: list[list[str]], k1=1.4, b=0.75) -> np.ndarray:
    N = len(docs)
    avg = sum(len(d) for d in docs) / max(1, N)
    df = _counts([t for d in docs for t in set(d)])
    out = np.zeros(N)
    for i, d in enumerate(docs):
        tf = _counts(d)
        for q in set(query):
            if q in tf:
                idf = math.log(1 + (N - df[q] + 0.5) / (df[q] + 0.5))
                out[i] += idf * tf[q] * (k1 + 1) / (tf[q] + k1 * (1 - b + b * len(d) / avg))
    return out


def search(query: str, k: int = 3) -> list[Hit]:
    index = load_index()
    rows = index["chunks"]
    if not rows:
        return []
    q_toks = tokens(query)
    bm = _bm25(q_toks, [tokens(_retrieval_text(r)) for r in rows])
    try:
        qv = np.array(embedder_for(index["embedder"]).embed([query], task="query")[0])
        cos = np.array([float(np.dot(qv, r["embedding"])) for r in rows])
    except Exception:              # noqa: BLE001 — query embedding unavailable (e.g. no key now): BM25 only
        cos = np.zeros(len(rows))
    bm_n = bm / bm.max() if bm.max() > 0 else bm
    score = 0.6 * np.clip(cos, 0, 1) + 0.4 * bm_n
    if bm.max() == 0 and cos.max() < 0.15:
        return []                  # nothing relevant
    order = np.argsort(-score)[:k]
    return [Hit(rows[i]["id"], rows[i]["doc_id"], rows[i]["title"], rows[i]["url"], rows[i]["section"],
                rows[i]["text"], round(float(score[i]), 4)) for i in order if score[i] > 0]
