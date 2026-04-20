"""Retriever Agent — hybrid dense + BM25 + cross-encoder rerank.

Designed to be constructed once per process (indices are cached in memory)
and reused across requests. Safe to use without Chroma (falls back to
BM25 + embedding-similarity over in-memory chunks).
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Iterable

import numpy as np

from backend.config import get_settings
from backend.data.ingest import DocChunk, iter_all_chunks
from backend.llm.embeddings import aembed, cosine_similarity, embed
from backend.llm.reranker import arerank
from backend.logging_config import get_logger, log_stage
from backend.models.schemas import RetrievedChunk

logger = get_logger(__name__)


@dataclass
class _ChunkIndex:
    chunks: list[DocChunk]
    embeddings: np.ndarray  # shape (n, d)
    bm25: "BM25Okapi"


def _tokenize(text: str) -> list[str]:
    return [t for t in text.lower().split() if t.isalnum() or len(t) > 2]


class Retriever:
    """Hybrid retriever. Built once, reused across requests."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._index: _ChunkIndex | None = None
        self._chroma_collection = None

    # ------------------------------------------------------------------
    def build(self, chunks: Iterable[DocChunk] | None = None) -> None:
        from rank_bm25 import BM25Okapi

        chunks = list(chunks) if chunks is not None else list(iter_all_chunks())
        if not chunks:
            logger.warning("retriever_built_empty")
            self._index = _ChunkIndex(chunks=[], embeddings=np.zeros((0, 1)), bm25=BM25Okapi([["empty"]]))
            return
        embeddings = embed([c.text for c in chunks])
        bm25 = BM25Okapi([_tokenize(c.text) for c in chunks])
        self._index = _ChunkIndex(chunks=chunks, embeddings=embeddings, bm25=bm25)
        logger.info("retriever_built", n=len(chunks))

    def _ensure(self) -> _ChunkIndex:
        if self._index is None:
            self.build()
        assert self._index is not None
        return self._index

    # ------------------------------------------------------------------
    def _dense_topk(self, query_vec: np.ndarray, k: int) -> list[tuple[int, float]]:
        idx = self._ensure()
        if idx.embeddings.shape[0] == 0:
            return []
        scores = idx.embeddings @ query_vec
        k = min(k, len(scores))
        top = np.argpartition(-scores, k - 1)[:k]
        top_sorted = top[np.argsort(-scores[top])]
        return [(int(i), float(scores[i])) for i in top_sorted]

    def _bm25_topk(self, query: str, k: int) -> list[tuple[int, float]]:
        idx = self._ensure()
        if not idx.chunks:
            return []
        scores = idx.bm25.get_scores(_tokenize(query))
        k = min(k, len(scores))
        top = np.argpartition(-scores, k - 1)[:k]
        top_sorted = top[np.argsort(-scores[top])]
        return [(int(i), float(scores[i])) for i in top_sorted]

    # ------------------------------------------------------------------
    async def retrieve(self, query: str, ticket_id: str = "-") -> tuple[list[RetrievedChunk], float]:
        """Return (top chunks, retrieval_quality_score)."""
        with log_stage("retriever", ticket_id=ticket_id) as span:
            idx = self._ensure()
            if not idx.chunks:
                span["decision"] = "empty_index"
                return [], 0.0

            query_vec_arr = await aembed([query])
            query_vec = query_vec_arr[0]

            dense = self._dense_topk(query_vec, self.settings.dense_top_k)
            keyword = self._bm25_topk(query, self.settings.keyword_top_k)

            # Reciprocal-rank-fusion-style merge over a unified set.
            merged: dict[int, float] = {}
            for rank, (i, _) in enumerate(dense):
                merged[i] = merged.get(i, 0.0) + 1.0 / (60 + rank)
            for rank, (i, _) in enumerate(keyword):
                merged[i] = merged.get(i, 0.0) + 1.0 / (60 + rank)

            candidates = sorted(merged.items(), key=lambda x: -x[1])[
                : max(self.settings.dense_top_k, self.settings.keyword_top_k)
            ]
            candidate_chunks = [idx.chunks[i] for i, _ in candidates]

            rerank_scores = await arerank(query, [c.text for c in candidate_chunks])
            ranked = sorted(
                zip(candidate_chunks, rerank_scores), key=lambda x: -x[1]
            )[: self.settings.rerank_top_k]

            result = [
                RetrievedChunk(
                    doc_id=c.doc_id,
                    title=c.title,
                    text=c.text,
                    score=float(s),
                    source_type=c.source_type,  # type: ignore[arg-type]
                )
                for c, s in ranked
            ]
            top3 = [s for _, s in ranked[:3]]
            quality = float(sum(top3) / len(top3)) if top3 else 0.0
            span["decision"] = f"retrieved_{len(result)}"
            span["retrieval_quality"] = round(quality, 3)
            return result, quality


_singleton: Retriever | None = None


def get_retriever() -> Retriever:
    global _singleton
    if _singleton is None:
        _singleton = Retriever()
        _singleton.build()
    return _singleton
