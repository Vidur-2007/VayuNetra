"""Download the official regulation PDFs and add their text to the RAG corpus, then rebuild the index (B12).

    python services/intel/scripts/fetch_regulations.py          # needs network access to the official hosts
    python services/intel/scripts/fetch_regulations.py --index  # only rebuild data/regulations/index.json

PDFs go to data/regulations/pdf/ (gitignored: third-party files); extracted text goes to
data/regulations/pdf_text/<id>.md with title + source URL front matter, next to the curated summaries in corpus/.
Hosts that refuse or time out are reported and skipped; the curated summaries stay the fallback.
"""
import sys
from pathlib import Path

import httpx

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
from vayunetra_intel import rag  # noqa: E402

SOURCES = [
    ("naaqs_2009_pdf", "CPCB National Ambient Air Quality Standards (2009)",
     "https://cpcb.nic.in/uploads/National_Ambient_Air_Quality_Standards.pdf"),
    ("who_aqg_2021_exec_pdf", "WHO global air quality guidelines (2021): executive summary",
     "https://iris.who.int/bitstream/handle/10665/345334/9789240034433-eng.pdf"),
]


def fetch() -> None:
    pdf_dir, txt_dir = rag.REG_DIR / "pdf", rag.REG_DIR / "pdf_text"
    pdf_dir.mkdir(exist_ok=True)
    txt_dir.mkdir(exist_ok=True)
    try:
        from pypdf import PdfReader
    except ImportError:
        print("pip install pypdf to extract text")
        return
    for sid, title, url in SOURCES:
        try:
            r = httpx.get(url, timeout=40, follow_redirects=True, headers={"User-Agent": "VayuNetra-RAG/1.0"})
            r.raise_for_status()
            if not r.content.startswith(b"%PDF"):
                raise ValueError(f"not a PDF ({r.headers.get('content-type')})")
        except Exception as e:      # noqa: BLE001
            print(f"skip {sid}: {type(e).__name__} {e}")
            continue
        pdf = pdf_dir / f"{sid}.pdf"
        pdf.write_bytes(r.content)
        text = "\n".join((p.extract_text() or "") for p in PdfReader(str(pdf)).pages)
        body = "\n\n".join(f"## Page {i + 1}\n{t}" for i, t in enumerate(text.split("\f")) if t.strip())
        (txt_dir / f"{sid}.md").write_text(f"---\nid: {sid}\ntitle: {title}\nurl: {url}\nkind: extracted PDF text\n"
                                           f"---\n\n{body}\n", encoding="utf-8")
        print(f"added {sid}: {len(text)} characters")


if __name__ == "__main__":
    if "--index" not in sys.argv:
        fetch()
    idx = rag.build_index()
    print(f"index: {len(idx['chunks'])} chunks, embedder {idx['embedder']}")
    print(f"doc_chunks rows written: {rag.store_chunks(idx)}")
