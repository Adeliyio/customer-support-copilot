"""Strongly-typed contracts between pipeline stages.

Every agent must accept and return one of these models so stages remain
swappable and independently testable.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------
IntentLabel = Literal[
    "billing",
    "technical",
    "account",
    "shipping",
    "complaint",
    "refund",
    "abuse",
    "legal",
    "unknown",
]
UrgencyLevel = Literal["low", "medium", "high", "critical"]
Channel = Literal["email", "chat", "api"]
SourceType = Literal["knowledge_base", "past_ticket"]


class Decision(str, Enum):
    SUGGEST = "suggest"
    ESCALATE = "escalate"


class FeedbackAction(str, Enum):
    ACCEPTED = "accepted"
    EDITED = "edited"
    REJECTED = "rejected"
    ESCALATED = "escalated"


# ---------------------------------------------------------------------------
# Core domain models
# ---------------------------------------------------------------------------
def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Ticket(BaseModel):
    id: str
    text: str
    customer_id: str = "anonymous"
    created_at: datetime = Field(default_factory=_utcnow)
    channel: Channel = "email"


class IntentScore(BaseModel):
    label: IntentLabel
    confidence: float = Field(ge=0.0, le=1.0)


class ClassificationResult(BaseModel):
    intents: list[IntentLabel]
    intent_scores: list[IntentScore] = Field(default_factory=list)
    urgency: UrgencyLevel
    sentiment: float = Field(ge=-1.0, le=1.0)
    classifier_confidence: float = Field(ge=0.0, le=1.0)

    @field_validator("intents")
    @classmethod
    def _nonempty(cls, v: list[IntentLabel]) -> list[IntentLabel]:
        if not v:
            return ["unknown"]
        return v


class RetrievedChunk(BaseModel):
    doc_id: str
    title: str
    text: str
    score: float
    source_type: SourceType = "knowledge_base"


class GuardrailsResult(BaseModel):
    safe: bool
    flags: list[str] = Field(default_factory=list)
    revised_response: str | None = None


class PipelineState(BaseModel):
    ticket: Ticket
    classification: ClassificationResult | None = None
    retrieved_chunks: list[RetrievedChunk] = Field(default_factory=list)
    retrieval_quality_score: float = 0.0
    generated_response: str = ""
    guardrails_result: GuardrailsResult | None = None
    grounding_score: float = 0.0
    confidence_score: float = 0.0
    decision: Decision = Decision.SUGGEST
    escalation_reason: str | None = None
    explanation: str = ""


# ---------------------------------------------------------------------------
# Evaluation + feedback
# ---------------------------------------------------------------------------
class AgentFeedback(BaseModel):
    ticket_id: str
    action: FeedbackAction
    edited_response: str | None = None
    edit_distance: int | None = None
    escalation_confirmed: bool | None = None
    agent_id: str = "agent-1"
    timestamp: datetime = Field(default_factory=_utcnow)


class EvalScore(BaseModel):
    ticket_id: str
    grounding_score: float
    completeness_score: float
    tone_score: float
    coherence_score: float
    overall_score: float
    faithfulness: float
    answer_relevancy: float
    context_precision: float
    context_recall: float
    judge_reasoning: str
    judge_flags: list[str] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=_utcnow)


class GoldenEvalRun(BaseModel):
    run_timestamp: datetime = Field(default_factory=_utcnow)
    model_version: str
    prompt_version: str
    pass_rate: float
    category_results: dict[str, float]
    regressions: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# API request/response shapes
# ---------------------------------------------------------------------------
class ProcessTicketRequest(BaseModel):
    ticket_id: str | None = None
    text: str
    customer_id: str = "anonymous"
    channel: Channel = "email"


class ExplanationResponse(BaseModel):
    ticket_id: str
    classification: ClassificationResult | None
    retrieved_chunks: list[RetrievedChunk]
    confidence_score: float
    decision: Decision
    escalation_reason: str | None
    explanation: str
    generated_response: str
    grounding_score: float
    guardrails_flags: list[str] = Field(default_factory=list)


class FeedbackRequest(BaseModel):
    action: FeedbackAction
    edited_response: str | None = None
    escalation_confirmed: bool | None = None
    agent_id: str = "agent-1"


class JudgeRequest(BaseModel):
    ticket_id: str
    ticket_text: str
    retrieved_chunks: list[RetrievedChunk] = Field(default_factory=list)
    response: str
    urgency: UrgencyLevel = "medium"
    sentiment: float = 0.0
