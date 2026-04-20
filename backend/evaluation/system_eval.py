"""Layer 5 — escalation confusion matrix.

Cross-references each ticket's system `decision` against the agent's
final action:

- TP: system escalated AND agent confirmed (escalation_confirmed=1)
- FP: system escalated AND agent overrode (escalation_confirmed=0)
- FN: system suggested AND agent then escalated manually
- TN: system suggested AND agent accepted/edited

Target: precision >= 0.85.
"""
from __future__ import annotations

from sqlalchemy import select

from backend.db.database import session_scope
from backend.db.models import AgentFeedbackRecord, TicketRecord


async def confusion_matrix() -> dict:
    async with session_scope() as session:
        fb_rows = (await session.execute(select(AgentFeedbackRecord))).scalars().all()
        ticket_rows = (await session.execute(select(TicketRecord))).scalars().all()
    tickets = {t.id: t for t in ticket_rows}
    tp = fp = fn = tn = 0
    for fb in fb_rows:
        t = tickets.get(fb.ticket_id)
        if t is None:
            continue
        system_escalated = t.decision == "escalate"
        if system_escalated and fb.action == "escalated":
            if fb.escalation_confirmed == 1 or fb.escalation_confirmed is None:
                tp += 1
            else:
                fp += 1
        elif system_escalated and fb.action != "escalated":
            # system flagged but agent sent a reply anyway
            fp += 1
        elif (not system_escalated) and fb.action == "escalated":
            fn += 1
        elif (not system_escalated) and fb.action in {"accepted", "edited"}:
            tn += 1
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    accuracy = (tp + tn) / (tp + tn + fp + fn) if (tp + tn + fp + fn) else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "accuracy": accuracy,
    }
