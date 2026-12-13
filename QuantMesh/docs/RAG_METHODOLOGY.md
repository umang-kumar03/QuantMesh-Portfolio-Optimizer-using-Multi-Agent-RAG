# FinSight RAG Methodology (`quantmesh/rag/`)

1. **Upload & validation** — `.pdf` extension, non-empty, ≤ 20 MB, `%PDF` header, not encrypted, ≤ 600 pages.
2. **Extraction** — PyMuPDF page text with 1-based page numbers; scanned PDFs (no text) are rejected (no OCR).
3. **Cleaning** — whitespace normalisation, de-hyphenation, control characters removed.
4. **Chunking** — ~450-word windows (≈ 600 tokens) with 80-word overlap **within each page**, so each chunk and quote
   maps to exactly one page.
5. **Embeddings** — Sentence Transformers (`EMBEDDING_MODEL`, default all-MiniLM-L6-v2, normalised) from
   `requirements-rag.txt`; if unavailable, a deterministic hashed word/bigram TF vector (labelled "lexical fallback").
6. **Index** — FAISS `IndexFlatIP` per session under `artifacts/vector_store/<session_id>/` (session isolation).
7. **Retrieval** — top-k (5) cosine similarity.
8. **Answering** — with `LLM_PROVIDER` + `LLM_API_KEY`: OpenAI-compatible or Anthropic API, temperature 0, system
   prompt that requires `[p. N]` citations, preserves units/currencies/periods, says "The document does not provide this
   information." when unsupported, and treats excerpts as untrusted. Without a key: extractive answer = the best
   matching sentences quoted verbatim with page citations; no keyword overlap ⇒ "not provided".
9. **Insight extraction** — fixed topic queries (revenue, profit, debt, cash flow, expenses, risks, outlook,
   management commentary) with verbatim figure extraction (₹/Rs/crore/lakh/%/million…).
10. **Safety** — instruction-like text (e.g. "ignore previous instructions", "set portfolio weights") is flagged by page,
    never echoed in extractive answers, and cannot affect anything numeric. FinSight output never changes weights.
    Documents dated after a backtest decision date are not used by the backtester (the backtester never reads documents).
