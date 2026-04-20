"""Local cross-encoder reranker (no external API required).

Uses `cross-encoder/ms-marco-MiniLM-L-6-v2` by default. Falls back to a
lexical-overlap score if the model cannot be loaded (keeps the pipeline
resilient on constrained hardware).
"""
from __future__ import annotations

import asyncio
from typing import Sequence

from backend.config import get_settings
from backend.logging_config import get_logger

logger = get_logger(__name__)

_ce = None
_ce_failed = False


def _load():
    global _ce, _ce_failed
    if _ce is not None or _ce_failed:
        return _ce
    try:
        from sentence_transformers import CrossEncoder

        settings = get_settings()
        logger.info("reranker_loading", model=settings.reranker_model)
        _ce = CrossEncoder(settings.reranker_model)
        logger.info("reranker_loaded")
    except Exception as exc:  # pragma: no cover — hardware-dependent
        _ce_failed = True
        logger.warning("reranker_load_failed_using_fallback", error=str(exc))
    return _ce


def _lexical_overlap(query: str, doc: str) -> float:
    q_tokens = set(query.lower().split())
    d_tokens = set(doc.lower().split())
    if not q_tokens or not d_tokens:
        return 0.0
    return len(q_tokens & d_tokens) / max(1, len(q_tokens | d_tokens))


def rerank(query: str, docs: Sequence[str]) -> list[float]:
    """Return relevance scores (higher is better) aligned with `docs`."""
    model = _load()
    if model is None:
        return [_lexical_overlap(query, d) for d in docs]
    pairs = [(query, d) for d in docs]
    scores = model.predict(pairs).tolist()
    # Normalise to [0, 1] via sigmoid for stable downstream confidence math.
    import math

    return [1.0 / (1.0 + math.exp(-s)) for s in scores]


async def arerank(query: str, docs: Sequence[str]) -> list[float]:
    return await asyncio.to_thread(rerank, query, list(docs))
