"""Generator Agent — tone-adapted, streaming, grounded response generation.

Two entry points:
- `agenerate_stream(...)` yields tokens as they arrive from Llama 3.2 1B.
- `agenerate(...)` awaits the full response (used by the judge/eval paths).

Falls back to a deterministic template reply if Ollama is unavailable, so
the pipeline always returns *something* for the human agent to review
(and the escalation layer will still mark low-confidence cases).
"""
from __future__ import annotations

from typing import AsyncIterator

from backend.llm import prompts
from backend.llm.ollama_client import OllamaUnavailableError, get_ollama_client
from backend.logging_config import get_logger, log_stage
from backend.models.schemas import ClassificationResult, RetrievedChunk, Ticket

logger = get_logger(__name__)

_SYSTEM_PROMPT = (
    "You are a senior customer support specialist writing replies to customers. "
    "You never invent facts. You always ground answers in the provided context. "
    "If the context does not cover the question, you politely say you will check with a teammate."
)


def _build_prompt(
    ticket: Ticket,
    chunks: list[RetrievedChunk],
    classification: ClassificationResult | None,
) -> str:
    sentiment = classification.sentiment if classification else 0.0
    urgency = classification.urgency if classification else "medium"
    return prompts.render(
        "generator",
        ticket_text=ticket.text,
        chunks=[c.model_dump() for c in chunks],
        sentiment=sentiment,
        urgency=urgency,
    )


def _fallback_response(ticket: Ticket, chunks: list[RetrievedChunk]) -> str:
    """Deterministic template so a reviewer always sees something useful."""
    if not chunks:
        return (
            "Thanks for reaching out — I've received your message and will loop in "
            "a teammate who can look into this in detail. We'll follow up shortly.\n\n— Support Team"
        )
    refs = ", ".join(c.doc_id for c in chunks[:3])
    return (
        "Thanks for reaching out. Based on our policy documentation "
        f"({refs}) we're reviewing your request and will follow up with specifics shortly. "
        "In the meantime, please reply with any order or account ID that will help us move faster.\n\n— Support Team"
    )


async def agenerate_stream(
    ticket: Ticket,
    chunks: list[RetrievedChunk],
    classification: ClassificationResult | None,
) -> AsyncIterator[str]:
    with log_stage("generator_stream", ticket_id=ticket.id) as span:
        prompt = _build_prompt(ticket, chunks, classification)
        try:
            async for token in get_ollama_client().stream(
                prompt, system=_SYSTEM_PROMPT, temperature=0.3, max_tokens=600
            ):
                yield token
            span["decision"] = "ok"
        except OllamaUnavailableError:
            span["decision"] = "fallback"
            logger.warning("generator_fallback", ticket_id=ticket.id)
            # yield the fallback in a single chunk so SSE still completes
            yield _fallback_response(ticket, chunks)


async def agenerate(
    ticket: Ticket,
    chunks: list[RetrievedChunk],
    classification: ClassificationResult | None,
) -> str:
    with log_stage("generator", ticket_id=ticket.id) as span:
        prompt = _build_prompt(ticket, chunks, classification)
        try:
            txt = await get_ollama_client().generate(
                prompt, system=_SYSTEM_PROMPT, temperature=0.3, max_tokens=600
            )
            span["decision"] = "ok"
            return txt.strip() or _fallback_response(ticket, chunks)
        except OllamaUnavailableError:
            span["decision"] = "fallback"
            logger.warning("generator_fallback", ticket_id=ticket.id)
            return _fallback_response(ticket, chunks)
