"""Classifier Agent.

Uses Llama 3.2 1B with JSON-mode for multi-label intent + urgency + sentiment.
Includes a deterministic keyword+heuristic fallback for reliability on a
small model.
"""
from __future__ import annotations

import re
from typing import get_args

from backend.llm import prompts
from backend.llm.ollama_client import OllamaUnavailableError, get_ollama_client
from backend.logging_config import get_logger, log_stage
from backend.models.schemas import (
    ClassificationResult,
    IntentLabel,
    IntentScore,
    Ticket,
    UrgencyLevel,
)

logger = get_logger(__name__)

_ALLOWED_INTENTS = set(get_args(IntentLabel))
_ALLOWED_URGENCY = set(get_args(UrgencyLevel))

# --- Deterministic keyword fallbacks -------------------------------------
_KEYWORD_INTENTS: list[tuple[IntentLabel, tuple[str, ...]]] = [
    ("billing", ("charge", "charged", "invoice", "bill", "payment", "subscription")),
    ("refund", ("refund", "money back", "reimburse")),
    ("shipping", ("shipping", "delivery", "package", "arrive", "tracking", "courier")),
    ("technical", ("bug", "error", "crash", "broken", "not working", "issue", "login fails")),
    ("account", ("password", "locked", "can't log in", "hacked", "2fa", "reset")),
    ("abuse", ("stupid", "idiot", "f**k", "fuck", "trash", "scam")),
    ("legal", ("lawsuit", "sue", "legal", "gdpr", "subpoena")),
    ("complaint", ("angry", "disappointed", "unhappy", "horrible", "terrible")),
]

_URGENCY_KEYWORDS: list[tuple[UrgencyLevel, tuple[str, ...]]] = [
    ("critical", ("outage", "down", "cannot access", "security breach", "sue", "lawsuit")),
    ("high", ("urgent", "asap", "immediately", "blocked", "need it now")),
    ("low", ("just wondering", "when you have time", "low priority", "fyi")),
]

_NEGATIVE_WORDS = {
    "angry", "frustrated", "terrible", "horrible", "hate", "disappointed",
    "useless", "scam", "never", "worst", "awful", "stupid",
}
_POSITIVE_WORDS = {"great", "thanks", "love", "awesome", "amazing", "excellent", "perfect"}


def _sentiment_heuristic(text: str) -> float:
    lower = text.lower()
    neg = sum(1 for w in _NEGATIVE_WORDS if w in lower)
    pos = sum(1 for w in _POSITIVE_WORDS if w in lower)
    if not (neg or pos):
        # caps-lock ratio as a mild signal
        letters = [c for c in text if c.isalpha()]
        if letters:
            caps_ratio = sum(1 for c in letters if c.isupper()) / len(letters)
            if caps_ratio > 0.5:
                return -0.6
        return 0.0
    raw = (pos - neg) / (pos + neg)
    return max(-1.0, min(1.0, raw))


def _keyword_classify(text: str) -> ClassificationResult:
    lower = text.lower()
    intents: list[IntentLabel] = []
    intent_scores: list[IntentScore] = []
    for label, keywords in _KEYWORD_INTENTS:
        hits = sum(1 for k in keywords if k in lower)
        if hits:
            intents.append(label)
            intent_scores.append(
                IntentScore(label=label, confidence=min(1.0, 0.5 + 0.1 * hits))
            )
    if not intents:
        intents = ["unknown"]
        intent_scores = [IntentScore(label="unknown", confidence=0.3)]
    urgency: UrgencyLevel = "medium"
    for level, keywords in _URGENCY_KEYWORDS:
        if any(k in lower for k in keywords):
            urgency = level
            break
    sentiment = _sentiment_heuristic(text)
    if sentiment < -0.7:
        urgency = "high" if urgency == "medium" else urgency
    return ClassificationResult(
        intents=intents,
        intent_scores=intent_scores,
        urgency=urgency,
        sentiment=sentiment,
        classifier_confidence=max(s.confidence for s in intent_scores),
    )


def _validate_llm_result(data: dict) -> ClassificationResult | None:
    try:
        raw_intents = data.get("intents") or ["unknown"]
        intents = [i for i in raw_intents if i in _ALLOWED_INTENTS] or ["unknown"]
        urgency = data.get("urgency", "medium")
        if urgency not in _ALLOWED_URGENCY:
            urgency = "medium"
        sentiment = float(data.get("sentiment", 0.0))
        sentiment = max(-1.0, min(1.0, sentiment))
        confidence = float(data.get("confidence", 0.5))
        confidence = max(0.0, min(1.0, confidence))
        return ClassificationResult(
            intents=intents,  # type: ignore[arg-type]
            intent_scores=[IntentScore(label=i, confidence=confidence) for i in intents],
            urgency=urgency,  # type: ignore[arg-type]
            sentiment=sentiment,
            classifier_confidence=confidence,
        )
    except (TypeError, ValueError):
        return None


async def classify(ticket: Ticket) -> ClassificationResult:
    """Classify a ticket. Always returns a valid ClassificationResult."""
    with log_stage("classifier", ticket_id=ticket.id) as span:
        prompt = prompts.render("classifier", ticket_text=ticket.text.replace('"', "'"))
        try:
            data = await get_ollama_client().generate_json(prompt, temperature=0.0, max_tokens=200)
            result = _validate_llm_result(data) if data else None
            if result is None:
                span["decision"] = "fallback_keyword"
                logger.warning("classifier_llm_invalid_fallback", ticket_id=ticket.id)
                result = _keyword_classify(ticket.text)
            else:
                span["decision"] = "llm"
            return result
        except OllamaUnavailableError:
            span["decision"] = "fallback_ollama_unavailable"
            logger.warning("classifier_ollama_unavailable", ticket_id=ticket.id)
            return _keyword_classify(ticket.text)
