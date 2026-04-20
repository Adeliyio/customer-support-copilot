"""Layer 4 — agent feedback analytics.

Every agent action (accept / edit / reject / escalate) is persisted with
Levenshtein edit distance and used to compute acceptance/edit/rejection
rates surfaced in the admin dashboard.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from backend.db.database import session_scope
from backend.db.models import AgentFeedbackRecord, EvalScoreRecord, TicketRecord
from backend.logging_config import get_logger
from backend.models.schemas import AgentFeedback, FeedbackAction

logger = get_logger(__name__)


def _levenshtein(a: str, b: str) -> int:
    try:
        import Levenshtein

        return Levenshtein.distance(a, b)
    except Exception:  # pragma: no cover
        # pure-python fallback
        if a == b:
            return 0
        if not a:
            return len(b)
        if not b:
            return len(a)
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a, 1):
            curr = [i] + [0] * len(b)
            for j, cb in enumerate(b, 1):
                cost = 0 if ca == cb else 1
                curr[j] = min(
                    curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost
                )
            prev = curr
        return prev[-1]


async def record_feedback(
    ticket_id: str,
    action: FeedbackAction,
    edited_response: str | None = None,
    agent_id: str = "agent-1",
    escalation_confirmed: bool | None = None,
    suggestion: str | None = None,
) -> AgentFeedback:
    edit_distance: int | None = None
    if action is FeedbackAction.EDITED and edited_response and suggestion:
        edit_distance = _levenshtein(suggestion, edited_response)

    feedback = AgentFeedback(
        ticket_id=ticket_id,
        action=action,
        edited_response=edited_response,
        edit_distance=edit_distance,
        escalation_confirmed=escalation_confirmed,
        agent_id=agent_id,
    )
    async with session_scope() as session:
        session.add(
            AgentFeedbackRecord(
                ticket_id=ticket_id,
                agent_id=agent_id,
                action=action.value,
                edited_response=edited_response,
                edit_distance=edit_distance,
                escalation_confirmed=(None if escalation_confirmed is None else int(escalation_confirmed)),
            )
        )
    logger.info("feedback_recorded", ticket_id=ticket_id, action=action.value)
    return feedback


async def aggregate_stats() -> dict:
    """Acceptance / edit / rejection / escalation-override rates."""
    async with session_scope() as session:
        rows = (await session.execute(select(AgentFeedbackRecord))).scalars().all()
    if not rows:
        return {
            "total": 0,
            "acceptance_rate": 0.0,
            "edit_rate": 0.0,
            "rejection_rate": 0.0,
            "escalation_override_rate": 0.0,
            "avg_edit_distance": 0.0,
        }
    counts = Counter(r.action for r in rows)
    total = len(rows)
    edit_distances = [r.edit_distance for r in rows if r.edit_distance is not None]
    avg_edit = sum(edit_distances) / len(edit_distances) if edit_distances else 0.0
    overrides = sum(
        1
        for r in rows
        if r.action == FeedbackAction.ESCALATED.value
        and r.escalation_confirmed == 0
    )
    return {
        "total": total,
        "acceptance_rate": counts.get("accepted", 0) / total,
        "edit_rate": counts.get("edited", 0) / total,
        "rejection_rate": counts.get("rejected", 0) / total,
        "escalation_override_rate": overrides / max(1, counts.get("escalated", 0)),
        "avg_edit_distance": avg_edit,
    }


async def feedback_trends(days: int = 14) -> list[dict]:
    """Daily counts of accept/edit/reject/escalate over the last N days."""
    start = datetime.now(timezone.utc) - timedelta(days=days)
    async with session_scope() as session:
        rows = (
            await session.execute(
                select(AgentFeedbackRecord).where(AgentFeedbackRecord.timestamp >= start)
            )
        ).scalars().all()
    buckets: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in rows:
        day = r.timestamp.date().isoformat()
        buckets[day][r.action] += 1
    return [
        {"date": day, **dict(counts)} for day, counts in sorted(buckets.items())
    ]


async def low_scoring_candidates(limit: int = 20, threshold: float = 0.55) -> list[dict]:
    async with session_scope() as session:
        rows = (
            await session.execute(
                select(EvalScoreRecord, TicketRecord)
                .join(TicketRecord, TicketRecord.id == EvalScoreRecord.ticket_id)
                .where(EvalScoreRecord.overall_score < threshold)
                .order_by(EvalScoreRecord.overall_score.asc())
                .limit(limit)
            )
        ).all()
    return [
        {
            "ticket_id": es.ticket_id,
            "overall_score": es.overall_score,
            "grounding": es.grounding_score,
            "completeness": es.completeness_score,
            "text": tr.text if tr else "",
            "decision": tr.decision if tr else None,
        }
        for es, tr in rows
    ]
