"""Bounded, source-grounded PDF and text retrieval with local TF-IDF embeddings."""
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import faiss
import numpy as np
from pypdf import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer

from quantmesh.agents import CORPUS

MAX_BYTES = 4 * 1024 * 1024
MAX_PAGES = 60
MAX_TEXT = 150_000


@dataclass(frozen=True)
class Passage:
    source: str
    page: int | None
    text: str


def document_passages(name, raw):
    if len(raw) > MAX_BYTES:
        raise ValueError("Document exceeds the 4 MiB research limit.")
    name = Path(name).name
    try:
        if name.lower().endswith(".pdf"):
            document = PdfReader(BytesIO(raw))
            if document.is_encrypted or len(document.pages) > MAX_PAGES:
                raise ValueError("Use a readable, unencrypted PDF with at most 60 pages.")
            pages = ((number, page.extract_text() or "")
                     for number, page in enumerate(document.pages, 1))
        elif name.lower().endswith(".txt"):
            pages = [(None, raw.decode("utf-8"))]
        else:
            raise ValueError("Use a PDF or UTF-8 text file.")
        passages = []
        characters = 0
        for page, content in pages:
            characters += len(content)
            if characters > MAX_TEXT:
                raise ValueError("Document exceeds the extracted text limit.")
            words = content.split()
            for start in range(0, len(words), 150):
                passages.append(Passage(name, page, " ".join(words[start:start + 180])))
    except ValueError:
        raise
    except Exception:
        raise ValueError("Document text could not be extracted.") from None
    if not passages:
        raise ValueError("No readable text was found. Scanned PDFs require OCR before upload.")
    return passages


def retrieve_passages(question, passages=(), limit=4):
    if not 1 <= limit <= 10:
        raise ValueError("Retrieve between one and ten passages.")
    if len(question) > 1000:
        raise ValueError("Use a question of at most 1,000 characters.")
    corpus = [Passage(f"{item.id} · {item.title}", None, item.text) for item in CORPUS]
    corpus.extend(passages)
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), max_features=4096,
                                 dtype=np.float32, norm="l2")
    matrix = vectorizer.fit_transform([entry.text for entry in corpus]).toarray()
    query = vectorizer.transform([question]).toarray()
    index = faiss.IndexFlatIP(matrix.shape[1])
    index.add(matrix)
    scores, ids = index.search(query, min(limit, len(corpus)))
    return [(corpus[i], float(score)) for i, score in zip(ids[0], scores[0])
            if i >= 0 and score >= .08]
