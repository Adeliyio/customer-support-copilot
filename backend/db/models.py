"""SQLAlchemy ORM models mirroring the schema in projectidea.md."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Common declarative base."""


class TicketRecord(Base):
    """Persisted copy of processed tickets + the final pipeline state."""

    __tablename__ = "tickets"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    customer_id: Mapped[str] = mapped_column(String, default="anonymous")
    text: Mapped[str] = mapped_column(Text)
    channel: Mapped[str] = mapped_column(String, default="email")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    status: Mapped[str] = mapped_column(String, default="pending")  # pending/suggested/escalated/resolved
    pipeline_state: Mapped[dict] = mapped_column(JSON, default=dict)
    confidence_score: Mapped[float] = mapped_column(Float, default=0.0)
    decision: Mapped[str] = mapped_column(String, default="suggest")
    escalation_reason: Mapped[str | None] = mapped_column(String, nullable=True)


class EvalScoreRecord(Base):
    __tablename__ = "eval_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_id: Mapped[str] = mapped_column(String, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)

    grounding_score: Mapped[float] = mapped_column(Float, default=0.0)
    completeness_score: Mapped[float] = mapped_column(Float, default=0.0)
    tone_score: Mapped[float] = mapped_column(Float, default=0.0)
    coherence_score: Mapped[float] = mapped_column(Float, default=0.0)
    overall_score: Mapped[float] = mapped_column(Float, default=0.0)

    faithfulness: Mapped[float] = mapped_column(Float, default=0.0)
    answer_relevancy: Mapped[float] = mapped_column(Float, default=0.0)
    context_precision: Mapped[float] = mapped_column(Float, default=0.0)
    context_recall: Mapped[float] = mapped_column(Float, default=0.0)

    judge_reasoning: Mapped[str] = mapped_column(Text, default="")
    judge_flags: Mapped[list] = mapped_column(JSON, default=list)

    confidence_score: Mapped[float] = mapped_column(Float, default=0.0)  # store for calibration


class AgentFeedbackRecord(Base):
    __tablename__ = "agent_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_id: Mapped[str] = mapped_column(String, index=True)
    agent_id: Mapped[str] = mapped_column(String, default="agent-1")
    action: Mapped[str] = mapped_column(String)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    edited_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    edit_distance: Mapped[int | None] = mapped_column(Integer, nullable=True)
    escalation_confirmed: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 0/1


class GoldenEvalRunRecord(Base):
    __tablename__ = "golden_eval_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_timestamp: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    model_version: Mapped[str] = mapped_column(String)
    prompt_version: Mapped[str] = mapped_column(String)
    pass_rate: Mapped[float] = mapped_column(Float, default=0.0)
    category_results: Mapped[dict] = mapped_column(JSON, default=dict)
    regressions: Mapped[list] = mapped_column(JSON, default=list)
