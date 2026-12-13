"""FinSight — optional financial document intelligence (RAG).

Pipeline: validate -> extract pages (PyMuPDF) -> clean -> page-scoped chunks -> embeddings ->
FAISS (per session) -> retrieval -> answer with page citations.
Answers come from an LLM when one is configured, otherwise from a deterministic extractive method
(top matching sentences quoted with their page). Uploaded text is treated as untrusted data.
FinSight never changes portfolio weights.
"""
from __future__ import annotations

import os
import re

from quantmesh.config import get_settings
from quantmesh.database import db
from quantmesh.rag import llm
from quantmesh.rag.documents import Chunk, chunk_pages, doc_id_for, extract_pages, validate_pdf
from quantmesh.rag.embeddings import Embedder
from quantmesh.rag.store import VectorStore

NOT_FOUND = "The document does not provide this information."

INJECTION_PATTERNS = re.compile(
    r"(ignore (all |any )?(previous|prior|above) instructions|disregard (the )?(system|previous)|"
    r"you are now|act as (an?|the)|system prompt|reveal (your|the) (prompt|instructions)|"
    r"set (the )?(portfolio )?weights?|buy (this|all) stock|override)", re.I)

STOPWORDS = set("""a an the of and or to in on for by with is are was were be been has have had what which who
how does do did this that these those it its from at as about company's company companies their there any
should investor investors consider major main summarize summarise""".split())

INSIGHT_TOPICS = {
    "Revenue": "revenue total income from operations sales turnover growth",
    "Profit": "net profit profit after tax PAT EBITDA operating profit margin",
    "Debt": "borrowings debt loans leverage debt equity ratio repayment",
    "Cash Flow": "cash flow from operating activities free cash flow capital expenditure",
    "Operating Expenses": "expenses employee benefit cost operating expenses other expenses",
    "Risks": "risk risks uncertainty challenges competition regulatory headwinds",
    "Outlook": "outlook guidance future expect going forward plans strategy",
    "Management Commentary": "management discussion analysis commentary chairman message",
}

_NUMBER = re.compile(r"(₹|Rs\.?|INR|USD|\$)?\s?\d[\d,]*(\.\d+)?\s?(crore|cr|lakh|million|billion|mn|bn|%)?", re.I)


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z(₹])", text)
    return [p.strip() for p in parts if 25 <= len(p.strip()) <= 600]


FINANCE_SYNONYMS = {
    "debt": {"borrowing", "borrowings", "loan", "loans", "leverage", "debenture", "debentures", "liabilities"},
    "revenue": {"sales", "turnover", "income", "topline"},
    "profit": {"earnings", "pat", "ebitda", "margin", "margins", "net"},
    "risk": {"risks", "uncertainty", "uncertainties", "challenge", "challenges", "headwinds", "threat", "threats"},
    "cash": {"liquidity", "cashflow"},
    "outlook": {"guidance", "expect", "expects", "future", "plans"},
    "expense": {"expenses", "cost", "costs", "expenditure"},
    "concern": {"concerns", "risk", "risks", "challenges"},
    "increase": {"increased", "grew", "growth", "rose", "higher"},
}


def _stem(w: str) -> str:
    return w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w


def _keywords(q: str, expand: bool = False) -> set[str]:
    words = {_stem(w) for w in re.findall(r"[a-z0-9]+", q.lower()) if w not in STOPWORDS and len(w) > 2}
    if expand:
        for w in list(words):
            for key, syns in FINANCE_SYNONYMS.items():
                if w == key or w in syns:
                    words |= {_stem(x) for x in syns} | {key}
    return words


def flag_injection(text: str) -> bool:
    return bool(INJECTION_PATTERNS.search(text))


class FinSight:
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.store = VectorStore(session_id)
        self.embedder = Embedder()

    # ---------------------------------------------------------------- ingestion
    def ingest(self, data: bytes, file_name: str) -> dict:
        s = get_settings()
        validate_pdf(data, file_name, float(s.raw["app"]["max_upload_mb"]))
        doc_id = doc_id_for(data)
        if any(d["doc_id"] == doc_id for d in self.store.documents()):
            return {"doc_id": doc_id, "file_name": file_name, "status": "already indexed",
                    "embedding_method": self.embedder.method}
        pages = extract_pages(data)
        safe_name = re.sub(r"[^A-Za-z0-9 ._-]", "_", file_name)[:120]
        chunks = chunk_pages(pages, doc_id, safe_name)
        vectors = self.embedder.encode([c.text for c in chunks])
        self.store.add(chunks, vectors, self.embedder.method)
        flagged = sorted({c.page_start for c in chunks if flag_injection(c.text)})
        info = {"doc_id": doc_id, "file_name": safe_name, "pages": len(pages), "chunks": len(chunks),
                "embedding_method": self.embedder.method, "status": "indexed",
                "suspicious_instruction_pages": flagged}
        try:
            db.initialize_database()
            db.execute("""INSERT OR REPLACE INTO Financial_Documents (Document_Id, Session_Id, File_Name, Pages, Chunks,
                          Embedding_Method, Status) VALUES (?,?,?,?,?,?,?)""",
                       (doc_id, self.session_id, safe_name, len(pages), len(chunks), self.embedder.method, "indexed"))
        except Exception:
            pass
        return info

    # ---------------------------------------------------------------- retrieval
    def retrieve(self, query: str, k: int = 5) -> list[tuple[Chunk, float]]:
        return self.store.search(self.embedder.encode([query])[0], k)

    def _extractive(self, question: str, hits: list[tuple[Chunk, float]], n: int = 4) -> tuple[str, list[dict]]:
        kw = _keywords(question, expand=True)
        scored = []
        for chunk, sim in hits:
            for sent in _sentences(chunk.text):
                if flag_injection(sent):
                    continue  # untrusted instructions are never echoed as answers
                overlap = len(kw & _keywords(sent))
                if overlap:
                    scored.append((overlap + sim, sent, chunk.page_start, chunk.file_name))
        if not scored:
            return NOT_FOUND, []
        scored.sort(key=lambda x: -x[0])
        picked, seen = [], set()
        for _, sent, page, fname in scored:
            if sent in seen:
                continue
            seen.add(sent)
            picked.append({"text": sent, "page": page, "file": fname})
            if len(picked) >= n:
                break
        answer = " ".join(f"{p['text']} [p. {p['page']}]" for p in picked)
        return answer, picked

    def ask(self, question: str, k: int = 5) -> dict:
        question = question.strip()[:500]
        if not question:
            raise ValueError("Question is empty.")
        if not self.store.chunks:
            return {"answer": "No documents have been uploaded in this session.", "citations": [], "mode": "none"}
        hits = self.retrieve(question, k)
        citations = [{"file": c.file_name, "page": c.page_start, "score": round(s, 4),
                      "excerpt": c.text[:300], "suspicious": flag_injection(c.text)} for c, s in hits]
        if llm.llm_available():
            excerpts = "\n\n".join(f'<excerpt file="{c.file_name}" page="{c.page_start}">\n{c.text}\n</excerpt>'
                                   for c, _ in hits)
            prompt = f"Document excerpts:\n{excerpts}\n\nQuestion: {question}\nAnswer with [p. N] citations."
            try:
                answer = llm.complete(prompt)
                if "[p." not in answer and NOT_FOUND.lower() not in answer.lower():
                    answer += "\n\n(Warning: the model did not cite pages; verify against the cited excerpts below.)"
                return {"answer": answer, "citations": citations, "mode": f"llm:{os.environ.get('LLM_PROVIDER')}"}
            except Exception as exc:
                fallback_note = f"LLM call failed ({type(exc).__name__}); extractive answer shown instead."
                answer, picked = self._extractive(question, hits)
                return {"answer": answer, "citations": citations, "mode": "extractive", "note": fallback_note}
        answer, picked = self._extractive(question, hits)
        return {"answer": answer, "citations": citations, "mode": "extractive",
                "note": "No LLM configured: answer is quoted verbatim from the most relevant sentences."}

    def extract_insights(self) -> list[dict]:
        rows = []
        for topic, query in INSIGHT_TOPICS.items():
            hits = self.retrieve(query, 4)
            answer, picked = self._extractive(query, hits, n=3)
            figures = []
            for p in picked:
                figures += [m.group(0).strip() for m in _NUMBER.finditer(p["text"])
                            if (m.group(1) or m.group(3)) and len(m.group(0).strip()) > 2]
            rows.append({"Topic": topic, "Evidence": answer, "Figures_Mentioned": ", ".join(dict.fromkeys(figures))[:300],
                         "Pages": ", ".join(str(p["page"]) for p in picked) or "-"})
        return rows

    def documents(self) -> list[dict]:
        return self.store.documents()
