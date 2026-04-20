"""Confidence scorer + escalation decision.

Confidence formula (weights live in `config.Settings`):

    confidence = w_retrieval * retrieval_quality
               + w_grounding * grounding_score
               + w_classifier * classifier_confidence

The grounding score is computed by a lightweight Llama JSON call; if the
model is unavailable we fall back to an embedding-similarity heuristic so
the pipeline still produces a finite value (and the escalation path will
still trigger if it is low).
"""
from __future__ import annotations

from typing import Iterable

import numpy as np

from backend.config import get_settings
from backend.llm import prompts
from backend.llm.embeddings import aembed, cosine_similarity
from backend.llm.ollama_client import OllamaUnavailableError, get_ollama_client
from backend.logging_config import get_logger, log_stage
from backend.models.schemas import (
    ClassificationResult,
    Decision,
    PipelineState,
    RetrievedChunk,
)

logger = get_logger(__name__)


async def grounding_score(
    response: str,
    chunks: Iterable[RetrievedChunk],
    ticket_id: str = "-",
) -> float:
    """Return a 0..1 estimate of response grounding in retrieved context."""
    chunks = list(chunks)
    if not response.strip() or not chunks:
        return 0.0
    try:
        prompt = prompts.render(
            "grounding",
            response=response,
            chunks=[c.model_dump() for c in chunks],
        )
        data = await get_ollama_client().generate_json(prompt, temperature=0.0, max_tokens=200)
        if data and "grounding" in data:
            try:
                return max(0.0, min(1.0, float(data["grounding"])))
            except (TypeError, ValueError):
                pass
    except OllamaUnavailableError:
        logger.warning("grounding_llm_unavailable", ticket_id=ticket_id)

    # Fallback: cosine similarity of response to joined chunks
    joined = "\n".join(c.text for c in chunks)
    arrs = await aembed([response, joined])
    return max(0.0, cosine_similarity(arrs[0], arrs[1]))


def compute_confidence(
    retrieval_quality: float,
    grounding: float,
    classifier_confidence: float,
) -> float:
    s = get_settings()
    retrieval_weight = s.judge_weight_grounding  # 0.4 in projectidea, but also repurposed
    # Use the explicit formula from the spec: 0.4 / 0.4 / 0.2
    return max(
        0.0,
        min(
            1.0,
            0.4 * retrieval_quality + 0.4 * grounding + 0.2 * classifier_confidence,
        ),
    )


def decide(state: PipelineState) -> tuple[Decision, str]:
    """Return (decision, reason)."""
    s = get_settings()
    if state.escalation_reason:
        return Decision.ESCALATE, state.escalation_reason
    if state.guardrails_result and not state.guardrails_result.safe:
        return Decision.ESCALATE, f"guardrails_flags:{','.join(state.guardrails_result.flags)}"
    if state.classification and state.classification.urgency in {"high", "critical"}:
        return Decision.ESCALATE, f"urgency_{state.classification.urgency}"
    if state.confidence_score < s.escalation_confidence_threshold:
        return Decision.ESCALATE, f"low_confidence:{state.confidence_score:.2f}"
    return Decision.SUGGEST, "confidence_above_threshold"


def build_explanation(state: PipelineState) -> str:
    """Human-readable "why this answer?" summary for the dashboard."""
    chunk_lines = [
        f"- [{c.doc_id}] {c.title} (score {c.score:.2f})" for c in state.retrieved_chunks
    ]
    cls = state.classification
    cls_line = (
        f"Classification: {', '.join(cls.intents)} | urgency={cls.urgency} | sentiment={cls.sentiment:+.2f}"
        if cls
        else "Classification unavailable"
    )
    decision_line = (
        f"Decision: {state.decision.value.upper()} — {state.escalation_reason or 'n/a'}"
    )
    confidence_line = (
        f"Confidence: {state.confidence_score:.2%} "
        f"(retrieval={state.retrieval_quality_score:.2f}, "
        f"grounding={state.grounding_score:.2f}, "
        f"classifier={cls.classifier_confidence:.2f})"
        if cls
        else f"Confidence: {state.confidence_score:.2%}"
    )
    guard_line = (
        f"Guardrails: {'PASS' if state.guardrails_result and state.guardrails_result.safe else 'FLAGS ' + ','.join(state.guardrails_result.flags) if state.guardrails_result else 'n/a'}"
    )
    src_block = "\n".join(chunk_lines) if chunk_lines else "- (no sources retrieved)"
    return (
        f"{cls_line}\n{confidence_line}\n{guard_line}\n{decision_line}\n"
        f"Sources used:\n{src_block}"
    )


async def score_and_decide(state: PipelineState) -> PipelineState:
    """Compute grounding + confidence and attach a decision + explanation."""
    with log_stage("escalation", ticket_id=state.ticket.id) as span:
        cls: ClassificationResult | None = state.classification
        classifier_conf = cls.classifier_confidence if cls else 0.0
        g = await grounding_score(
            state.generated_response, state.retrieved_chunks, state.ticket.id
        )
        state.grounding_score = g
        state.confidence_score = compute_confidence(
            state.retrieval_quality_score, g, classifier_conf
        )
        decision, reason = decide(state)
        state.decision = decision
        if decision is Decision.ESCALATE and not state.escalation_reason:
            state.escalation_reason = reason
        state.explanation = build_explanation(state)
        span["decision"] = decision.value
        span["confidence"] = round(state.confidence_score, 3)
        return state
