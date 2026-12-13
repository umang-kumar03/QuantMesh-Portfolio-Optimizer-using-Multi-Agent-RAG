"""Session-isolated FAISS vector store (inner product on normalised vectors = cosine similarity)."""
from __future__ import annotations

import json
import re
import shutil
from dataclasses import asdict
from pathlib import Path

import faiss
import numpy as np

from quantmesh.config import get_settings
from quantmesh.rag.documents import Chunk

_SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")


def session_dir(session_id: str) -> Path:
    if not _SESSION_RE.match(session_id):
        raise ValueError("Invalid session id.")
    d = get_settings().path("vector_store_dir") / session_id
    d.mkdir(parents=True, exist_ok=True)
    return d


class VectorStore:
    def __init__(self, session_id: str):
        self.dir = session_dir(session_id)
        self.index: faiss.Index | None = None
        self.chunks: list[Chunk] = []
        self.meta: dict = {}
        self._load()

    def _load(self) -> None:
        idx, ch = self.dir / "index.faiss", self.dir / "chunks.json"
        if idx.exists() and ch.exists():
            self.index = faiss.read_index(str(idx))
            data = json.loads(ch.read_text(encoding="utf-8"))
            self.chunks = [Chunk(**c) for c in data["chunks"]]
            self.meta = data.get("meta", {})

    def add(self, chunks: list[Chunk], vectors: np.ndarray, embedding_method: str) -> None:
        if self.meta.get("embedding_method") and self.meta["embedding_method"] != embedding_method:
            raise ValueError("Embedding method changed for this session; clear the session store first.")
        if self.index is None:
            self.index = faiss.IndexFlatIP(vectors.shape[1])
        self.index.add(vectors.astype("float32"))
        self.chunks.extend(chunks)
        self.meta["embedding_method"] = embedding_method
        faiss.write_index(self.index, str(self.dir / "index.faiss"))
        (self.dir / "chunks.json").write_text(
            json.dumps({"chunks": [asdict(c) for c in self.chunks], "meta": self.meta}), encoding="utf-8")

    def search(self, query_vec: np.ndarray, k: int = 5, doc_ids: list[str] | None = None) -> list[tuple[Chunk, float]]:
        if self.index is None or not self.chunks:
            return []
        n = min(len(self.chunks), max(k * 4, k))
        scores, ids = self.index.search(query_vec.reshape(1, -1).astype("float32"), n)
        out = []
        for i, s in zip(ids[0], scores[0]):
            if i < 0:
                continue
            c = self.chunks[i]
            if doc_ids and c.doc_id not in doc_ids:
                continue
            out.append((c, float(s)))
            if len(out) >= k:
                break
        return out

    def documents(self) -> list[dict]:
        seen: dict[str, dict] = {}
        for c in self.chunks:
            d = seen.setdefault(c.doc_id, {"doc_id": c.doc_id, "file_name": c.file_name, "chunks": 0, "pages": 0})
            d["chunks"] += 1
            d["pages"] = max(d["pages"], c.page_end)
        return list(seen.values())

    def clear(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.index, self.chunks, self.meta = None, [], {}
