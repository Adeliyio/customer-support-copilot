"""Layer 1 — LLM-as-judge scoring.

Computes 4 weighted dimensions (grounding, completeness, tone, coherence)
using a secondary Llama call, with a deterministic fallback that uses
embedding similarity and response length heuristics so the pipeline never
stalls without a score.
"""
from __future__ import annotations

from typing import Iterable

from backend.config import get_settings
from backend.llm import prompts
from backend.llm.embeddings import aembed, cosine_similarity
from backend.llm.ollama_client import OllamaUnavailableError, get_ollama_client
from backend.logging_config import get_logger, log_stage
from backend.models.schemas import RetrievedChunk

logger = get_logger(__name__)


async def judge(
    ticket_text: str,
    response: str,
    chunks: Iterable[RetrievedChunk],
    urgency: str = "medium",
    sentiment: float = 0.0,
    ticket_id: str = "-",
) -> dict:
    """Return full judge payload with 4 dimensions + overall + reasoning + flags."""
    with log_stage("judge", ticket_id=ticket_id) as span:
        chunks = list(chunks)
        data: dict = {}
        try:
            prompt = prompts.render(
                "judge",
                ticket_text=ticket_text,
                response=response,
                chunks=[c.model_dump() for c in chunks],
                urgency=urgency,
                sentiment=round(sentiment, 2),
            )
            data = await get_ollama_client().generate_json(
                prompt, temperature=0.0, max_tokens=500
            )
        except OllamaUnavailableError:
            logger.warning("judge_llm_unavailable", ticket_id=ticket_id)

        grounding = _clamp(data.get("grounding"), fallback=None)
        completeness = _clamp(data.get("completeness"), fallback=None)
        tone = _clamp(data.get("tone"), fallback=None)
        coherence = _clamp(data.get("coherence"), fallback=None)
        reasoning = str(data.get("reasoning", "")).strip()
        flags = [str(f) for f in (data.get("flags") or [])]

        # Heuristic fallbacks where missing
        if grounding is None:
            grounding = await _grounding_fallback(response, chunks)
        if completeness is None:
            completeness = _completeness_heuristic(response)
        if tone is None:
            tone = _tone_heuristic(response, urgency, sentiment)
        if coherence is None:
            coherence = _coherence_heuristic(response)

        s = get_settings()
        overall = (
            s.judge_weight_grounding * grounding
            + s.judge_weight_completeness * completeness
            + s.judge_weight_tone * tone
            + s.judge_weight_coherence * coherence
        )
        overall = max(0.0, min(1.0, overall))
        span["overall"] = round(overall, 3)
        return {
            "grounding_score": grounding,
            "completeness_score": completeness,
            "tone_score": tone,
            "coherence_score": coherence,
            "overall_score": overall,
            "reasoning": reasoning,
            "flags": flags,
        }


def _clamp(v, fallback):
    try:
        if v is None:
            return fallback
        return max(0.0, min(1.0, float(v)))
    except (TypeError, ValueError):
        return fallback


async def _grounding_fallback(response: str, chunks: list[RetrievedChunk]) -> float:
    if not response.strip() or not chunks:
        return 0.0
    joined = "\n".join(c.text for c in chunks)
    arrs = await aembed([response, joined])
    return max(0.0, cosine_similarity(arrs[0], arrs[1]))


def _completeness_heuristic(response: str) -> float:
    n = len(response.split())
    if n < 20:
        return 0.3
    if n < 60:
        return 0.6
    if n < 250:
        return 0.8
    return 0.6  # overly long replies are penalised


_TONE_NEGATIVE_WORDS = {"unfortunately", "sorry", "apologise", "apologize", "understand"}
_TONE_REASSURANCE_WORDS = {"help", "will", "resolve", "support", "assist"}


def _tone_heuristic(response: str, urgency: str, sentiment: float) -> float:
    lower = response.lower()
    score = 0.5
    if sentiment < -0.3 and any(w in lower for w in _TONE_NEGATIVE_WORDS):
        score += 0.3
    if urgency in {"high", "critical"} and any(w in lower for w in _TONE_REASSURANCE_WORDS):
        score += 0.2
    return max(0.0, min(1.0, score))


def _coherence_heuristic(response: str) -> float:
    sentences = [s for s in response.split(".") if s.strip()]
    if not sentences:
        return 0.0
    if len(sentences) < 2:
        return 0.4
    return 0.85
