"""Local embeddings via sentence-transformers.

Loaded lazily on first use so the server can start without the model weights
fully cached (avoids blocking the process boot on cold-start download).
"""
from __future__ import annotations

import asyncio
from typing import Iterable

import numpy as np

from backend.config import get_settings
from backend.logging_config import get_logger

logger = get_logger(__name__)

_model = None
_dim: int | None = None


def _load():
    global _model, _dim
    if _model is None:
        from sentence_transformers import SentenceTransformer

        settings = get_settings()
        logger.info("embedding_model_loading", model=settings.embedding_model)
        _model = SentenceTransformer(settings.embedding_model)
        _dim = _model.get_sentence_embedding_dimension()
        logger.info("embedding_model_loaded", dim=_dim)
    return _model


def embed(texts: Iterable[str]) -> np.ndarray:
    """Synchronous embed — use `aembed` on async hot paths."""
    model = _load()
    arr = model.encode(list(texts), normalize_embeddings=True, convert_to_numpy=True)
    return arr


async def aembed(texts: Iterable[str]) -> np.ndarray:
    """Run embedding in a thread so the event loop is not blocked."""
    return await asyncio.to_thread(embed, list(texts))


def dimension() -> int:
    _load()
    assert _dim is not None
    return _dim


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity for already-normalised vectors or raw vectors."""
    if a.ndim != 1 or b.ndim != 1:
        raise ValueError("cosine_similarity expects 1-D vectors")
    denom = (np.linalg.norm(a) * np.linalg.norm(b)) or 1.0
    return float(np.dot(a, b) / denom)
