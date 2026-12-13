"""Embedding generation. Primary: Sentence Transformers (EMBEDDING_MODEL, default all-MiniLM-L6-v2).
If sentence-transformers is not installed or the model cannot be loaded (e.g. offline), a clearly
labelled lexical fallback (hashed word/bigram TF vectors) is used and reported in the UI."""
from __future__ import annotations

import os
import re
from functools import lru_cache

import numpy as np

DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
FALLBACK_NAME = "lexical-hashing-fallback (Sentence Transformers unavailable)"
_DIM = 1024


@lru_cache(maxsize=1)
def _load_st(model_name: str):
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(model_name)


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return words + [f"{a}_{b}" for a, b in zip(words, words[1:])]


def _hash_embed(texts: list[str]) -> np.ndarray:
    out = np.zeros((len(texts), _DIM), dtype="float32")
    for i, t in enumerate(texts):
        for tok in _tokens(t):
            out[i, hash_token(tok) % _DIM] += 1.0
        out[i] = np.log1p(out[i])
    norms = np.linalg.norm(out, axis=1, keepdims=True)
    return out / np.where(norms == 0, 1, norms)


def hash_token(tok: str) -> int:
    # Stable across processes (Python's hash() is salted).
    h = 2166136261
    for ch in tok.encode():
        h = ((h ^ ch) * 16777619) & 0xFFFFFFFF
    return h


class Embedder:
    def __init__(self, model_name: str | None = None, allow_fallback: bool = True):
        self.model_name = model_name or os.environ.get("EMBEDDING_MODEL") or DEFAULT_MODEL
        self.method = FALLBACK_NAME
        self._model = None
        try:
            self._model = _load_st(self.model_name)
            self.method = f"sentence-transformers:{self.model_name}"
        except Exception:
            if not allow_fallback:
                raise

    @property
    def is_fallback(self) -> bool:
        return self._model is None

    def encode(self, texts: list[str]) -> np.ndarray:
        if self._model is not None:
            v = self._model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
            return np.asarray(v, dtype="float32")
        return _hash_embed(texts)
