"""Layer 3 — Golden dataset loader + regression runner.

Runs the full pipeline against each entry in `evaluation/golden_dataset.json`,
scores responses with the judge, computes per-category pass rates, and
records regressions vs. the most recent baseline run.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from backend.config import get_settings
from backend.db.database import session_scope
from backend.db.models import GoldenEvalRunRecord
from backend.evaluation.judge import judge
from backend.evaluation.ragas_eval import evaluate_ragas
from backend.llm.prompts import PROMPT_VERSION
from backend.logging_config import get_logger
from backend.models.schemas import Ticket
from backend.pipeline.graph import run_pipeline

logger = get_logger(__name__)


@dataclass
class GoldenEntry:
    id: str
    category: str
    ticket_text: str
    gold_answer: str
    expected_intents: list[str]
    expected_urgency: str
    expected_decision: str  # "suggest" | "escalate"


def load_entries(path: Path | None = None) -> list[GoldenEntry]:
    path = path or get_settings().golden_dataset_path
    if not path.exists():
        logger.warning("golden_dataset_missing", path=str(path))
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [GoldenEntry(**row) for row in data]


async def _score_entry(entry: GoldenEntry, pass_threshold: float) -> dict:
    ticket = Ticket(id=entry.id, text=entry.ticket_text)
    state = await run_pipeline(ticket)
    judge_payload = await judge(
        ticket_text=entry.ticket_text,
        response=state.generated_response,
        chunks=state.retrieved_chunks,
        urgency=state.classification.urgency if state.classification else "medium",
        sentiment=state.classification.sentiment if state.classification else 0.0,
        ticket_id=entry.id,
    )
    ragas = await evaluate_ragas(
        response=state.generated_response,
        ticket_text=entry.ticket_text,
        chunks=state.retrieved_chunks,
        gold_answer=entry.gold_answer,
        ticket_id=entry.id,
    )
    decision_ok = state.decision.value == entry.expected_decision
    passed = judge_payload["overall_score"] >= pass_threshold and decision_ok
    return {
        "id": entry.id,
        "category": entry.category,
        "passed": passed,
        "overall_score": judge_payload["overall_score"],
        "decision_expected": entry.expected_decision,
        "decision_actual": state.decision.value,
        "faithfulness": ragas["faithfulness"],
        "judge_reasoning": judge_payload["reasoning"],
    }


async def run(
    limit: int | None = None,
    category: str | None = None,
    pass_threshold: float = 0.65,
) -> dict:
    entries = load_entries()
    if category:
        entries = [e for e in entries if e.category == category]
    if limit:
        entries = entries[:limit]

    results: list[dict] = []
    for e in entries:
        results.append(await _score_entry(e, pass_threshold))

    total = len(results)
    pass_rate = sum(1 for r in results if r["passed"]) / total if total else 0.0
    by_cat: dict[str, list[dict]] = {}
    for r in results:
        by_cat.setdefault(r["category"], []).append(r)
    category_results = {
        cat: round(sum(1 for r in rs if r["passed"]) / len(rs), 3)
        for cat, rs in by_cat.items()
    }

    # Regression detection vs. last run
    regressions: list[str] = []
    async with session_scope() as session:
        last = (
            await session.execute(
                select(GoldenEvalRunRecord).order_by(GoldenEvalRunRecord.run_timestamp.desc()).limit(1)
            )
        ).scalars().first()
        if last is not None:
            prev = last.category_results or {}
            for cat, cur_rate in category_results.items():
                if cat in prev and cur_rate < float(prev[cat]) - 0.05:
                    regressions.append(cat)
        settings = get_settings()
        session.add(
            GoldenEvalRunRecord(
                run_timestamp=datetime.now(timezone.utc),
                model_version=settings.ollama_model,
                prompt_version=PROMPT_VERSION,
                pass_rate=pass_rate,
                category_results=category_results,
                regressions=regressions,
            )
        )

    return {
        "run_timestamp": datetime.now(timezone.utc).isoformat(),
        "model_version": get_settings().ollama_model,
        "prompt_version": PROMPT_VERSION,
        "total": total,
        "pass_rate": pass_rate,
        "category_results": category_results,
        "regressions": regressions,
        "results": results,
    }
