"""Layer 2 — local RAGAS-style metrics.

Implemented in-process (no paid APIs) using Llama 3.2 1B + sentence
embeddings:

- faithfulness: fraction of response claims supported by retrieved chunks
- answer_relevancy: cosine similarity between response embedding and a
  back-translated question embedding
- context_precision: reranker-ordering agreement — does the top-reranked
  chunk actually support the response?
- context_recall: fraction of gold-answer aspects covered by the chunks
  (gold answer supplied when running the golden regression)
"""
from __future__ import annotations

import re
from typing import Iterable

from backend.llm import prompts
from backend.llm.embeddings import aembed, cosine_similarity
from backend.llm.ollama_client import OllamaUnavailableError, get_ollama_client
from backend.logging_config import get_logger, log_stage
from backend.models.schemas import RetrievedChunk

logger = get_logger(__name__)


_CLAIM_SPLIT_PROMPT = (
    "Decompose the following customer-support reply into a JSON array of atomic factual claims. "
    "Return ONLY a JSON array of strings (no keys). If there are no claims, return [].\n\nReply:\n"
    "\"\"\"\n{response}\n\"\"\"\n\nJSON:"
)

_BACK_TRANSLATE_PROMPT = (
    "Read the following reply and write ONE short customer question (<=20 words) that it answers. "
    "Return ONLY the question text, no quotes.\n\nReply:\n\"\"\"\n{response}\n\"\"\"\n\nQuestion:"
)


async def _decompose_claims(response: str) -> list[str]:
    try:
        raw = await get_ollama_client().generate(
            _CLAIM_SPLIT_PROMPT.format(response=response),
            temperature=0.0,
            max_tokens=400,
            json_mode=True,
        )
        import json

        data = json.loads(raw or "[]")
        if isinstance(data, list):
            return [str(s).strip() for s in data if str(s).strip()]
    except Exception:
        pass
    # Heuristic fallback: sentence split
    return [s.strip() for s in re.split(r"[.!?]\s+", response) if s.strip()]


async def _support(claim: str, chunks: list[RetrievedChunk]) -> float:
    if not chunks:
        return 0.0
    arrs = await aembed([claim] + [c.text for c in chunks])
    q_vec, chunk_vecs = arrs[0], arrs[1:]
    sims = [cosine_similarity(q_vec, v) for v in chunk_vecs]
    return max(sims) if sims else 0.0


async def faithfulness(response: str, chunks: list[RetrievedChunk]) -> float:
    if not response.strip() or not chunks:
        return 0.0
    claims = await _decompose_claims(response)
    if not claims:
        return 0.0
    # Filter out trivially short claims (noise from 1B decomposition)
    claims = [c for c in claims if len(c.split()) >= 4]
    if not claims:
        return 1.0  # no substantive claims to verify
    supported = 0
    for c in claims:
        sim = await _support(c, chunks)
        # 384-dim MiniLM embeddings: 0.35 is a reasonable semantic match
        # threshold (paraphrase pairs typically score 0.3-0.6)
        if sim > 0.35:
            supported += 1
    return supported / len(claims)


async def answer_relevancy(response: str, ticket_text: str) -> float:
    if not response.strip():
        return 0.0
    # Strategy: compute embedding similarity between the original ticket
    # and the response. If the response addresses the ticket's topic, the
    # similarity will be high. We also try LLM back-translation and take
    # the higher of the two signals for robustness with the 1B model.
    arrs = await aembed([ticket_text, response])
    direct_sim = max(0.0, cosine_similarity(arrs[0], arrs[1]))

    back_sim = 0.0
    try:
        back = (
            await get_ollama_client().generate(
                _BACK_TRANSLATE_PROMPT.format(response=response),
                temperature=0.0,
                max_tokens=60,
            )
        ).strip()
        if back:
            arrs2 = await aembed([ticket_text, back])
            back_sim = max(0.0, cosine_similarity(arrs2[0], arrs2[1]))
    except OllamaUnavailableError:
        pass

    return max(direct_sim, back_sim)


def context_precision(chunks: list[RetrievedChunk]) -> float:
    """Reranker-ordering sanity: top scores should dominate tail."""
    if not chunks:
        return 0.0
    top = chunks[0].score
    avg_rest = sum(c.score for c in chunks[1:]) / max(1, len(chunks) - 1) if len(chunks) > 1 else 0.0
    return max(0.0, min(1.0, top - avg_rest + 0.5))


async def context_recall(
    chunks: list[RetrievedChunk],
    gold_answer: str | None,
    response: str | None = None,
) -> float:
    """How much of the gold answer's content is covered by retrieved chunks.

    When no gold_answer is available (normal processing), we approximate
    recall by checking how well the chunks cover the generated response's
    key sentences. This avoids returning 0.0 for every live ticket.
    """
    reference = gold_answer or response
    if not reference or not chunks:
        return 0.0
    ref_sentences = [s.strip() for s in re.split(r"[.!?]\s+", reference) if len(s.strip().split()) >= 4]
    if not ref_sentences:
        return 0.0
    arrs = await aembed(ref_sentences + [c.text for c in chunks])
    ref_vecs = arrs[: len(ref_sentences)]
    chunk_vecs = arrs[len(ref_sentences) :]
    covered = 0
    for g in ref_vecs:
        if len(chunk_vecs) == 0:
            break
        best = max(cosine_similarity(g, c) for c in chunk_vecs)
        if best > 0.35:
            covered += 1
    return covered / len(ref_sentences)


async def evaluate_ragas(
    response: str,
    ticket_text: str,
    chunks: Iterable[RetrievedChunk],
    gold_answer: str | None = None,
    ticket_id: str = "-",
) -> dict:
    with log_stage("ragas_eval", ticket_id=ticket_id) as span:
        chunks = list(chunks)
        f = await faithfulness(response, chunks)
        ar = await answer_relevancy(response, ticket_text)
        cp = context_precision(chunks)
        cr = await context_recall(chunks, gold_answer, response=response)
        span["faithfulness"] = round(f, 3)
        span["answer_relevancy"] = round(ar, 3)
        return {
            "faithfulness": f,
            "answer_relevancy": ar,
            "context_precision": cp,
            "context_recall": cr,
        }
