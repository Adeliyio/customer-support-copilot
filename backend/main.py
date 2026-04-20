"""FastAPI entrypoint.

Exposes every endpoint listed in `projectidea.md` including streaming SSE
for ticket processing, the full `/eval/*` family, and knowledge-base
ingestion. Background judge + RAGAS scoring runs after every completed
`/tickets/process` so eval metrics accumulate automatically.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import AsyncIterator

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sse_starlette.sse import EventSourceResponse

from backend.agents import classifier, escalation, generator, guardrails
from backend.agents.retriever import get_retriever
from backend.config import get_settings
from backend.data.ingest import build_or_refresh_index
from backend.db.database import init_db, session_scope
from backend.db.models import (
    AgentFeedbackRecord,
    EvalScoreRecord,
    GoldenEvalRunRecord,
    TicketRecord,
)
from backend.evaluation import feedback as feedback_eval
from backend.evaluation import golden_dataset, system_eval
from backend.evaluation.judge import judge
from backend.evaluation.ragas_eval import evaluate_ragas
from backend.llm.ollama_client import get_ollama_client
from backend.logging_config import configure_logging, get_logger
from backend.models.schemas import (
    ClassificationResult,
    Decision,
    ExplanationResponse,
    FeedbackAction,
    FeedbackRequest,
    JudgeRequest,
    PipelineState,
    ProcessTicketRequest,
    Ticket,
)
from backend.pipeline.graph import run_pipeline

configure_logging(get_settings().log_level)
logger = get_logger(__name__)

app = FastAPI(title="Tommy's Customer Support Copilot", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Startup
# ---------------------------------------------------------------------------
@app.on_event("startup")
async def _startup() -> None:
    await init_db()
    # Run the data-ingestion pipeline (chunk + embed + index shipped KB and
    # past-ticket fixtures) so the retriever has something to work with from
    # the very first request. Idempotent — delete+recreate each collection.
    try:
        summary = await asyncio.to_thread(build_or_refresh_index)
        logger.info("auto_ingest_complete", **summary)
    except Exception as exc:  # pragma: no cover — defensive
        logger.error("auto_ingest_failed", error=str(exc))
    # Warm the retriever (builds BM25 + embeds once).
    await asyncio.to_thread(get_retriever)
    logger.info("app_started", model=get_settings().ollama_model)


@app.on_event("shutdown")
async def _shutdown() -> None:
    await get_ollama_client().close()


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------
@app.get("/health")
async def health() -> dict:
    ollama_ok = await get_ollama_client().health()
    return {
        "status": "ok",
        "ollama_reachable": ollama_ok,
        "model": get_settings().ollama_model,
    }


# ---------------------------------------------------------------------------
# Tickets — process (SSE), classify, retrieve, queue, explanation, feedback
# ---------------------------------------------------------------------------
async def _persist_ticket(state: PipelineState) -> None:
    async with session_scope() as session:
        existing = (
            await session.execute(select(TicketRecord).where(TicketRecord.id == state.ticket.id))
        ).scalars().first()
        status = (
            "escalated" if state.decision is Decision.ESCALATE else "suggested"
        )
        payload = state.model_dump(mode="json")
        if existing:
            existing.pipeline_state = payload
            existing.confidence_score = state.confidence_score
            existing.decision = state.decision.value
            existing.escalation_reason = state.escalation_reason
            existing.status = status
            existing.text = state.ticket.text
        else:
            session.add(
                TicketRecord(
                    id=state.ticket.id,
                    customer_id=state.ticket.customer_id,
                    text=state.ticket.text,
                    channel=state.ticket.channel,
                    status=status,
                    pipeline_state=payload,
                    confidence_score=state.confidence_score,
                    decision=state.decision.value,
                    escalation_reason=state.escalation_reason,
                )
            )


async def _background_eval(state: PipelineState) -> None:
    try:
        urgency = state.classification.urgency if state.classification else "medium"
        sentiment = state.classification.sentiment if state.classification else 0.0
        judge_payload = await judge(
            ticket_text=state.ticket.text,
            response=state.generated_response,
            chunks=state.retrieved_chunks,
            urgency=urgency,
            sentiment=sentiment,
            ticket_id=state.ticket.id,
        )
        ragas_payload = await evaluate_ragas(
            response=state.generated_response,
            ticket_text=state.ticket.text,
            chunks=state.retrieved_chunks,
            ticket_id=state.ticket.id,
        )
        async with session_scope() as session:
            session.add(
                EvalScoreRecord(
                    ticket_id=state.ticket.id,
                    grounding_score=judge_payload["grounding_score"],
                    completeness_score=judge_payload["completeness_score"],
                    tone_score=judge_payload["tone_score"],
                    coherence_score=judge_payload["coherence_score"],
                    overall_score=judge_payload["overall_score"],
                    faithfulness=ragas_payload["faithfulness"],
                    answer_relevancy=ragas_payload["answer_relevancy"],
                    context_precision=ragas_payload["context_precision"],
                    context_recall=ragas_payload["context_recall"],
                    judge_reasoning=judge_payload["reasoning"],
                    judge_flags=judge_payload["flags"],
                    confidence_score=state.confidence_score,
                )
            )
    except Exception as exc:  # pragma: no cover — background resilience
        logger.error("background_eval_failed", error=str(exc), ticket_id=state.ticket.id)


@app.post("/tickets/classify")
async def endpoint_classify(req: ProcessTicketRequest) -> ClassificationResult:
    ticket = Ticket(id=req.ticket_id or str(uuid.uuid4()), text=req.text, customer_id=req.customer_id, channel=req.channel)
    return await classifier.classify(ticket)


@app.post("/tickets/retrieve")
async def endpoint_retrieve(req: ProcessTicketRequest) -> dict:
    chunks, quality = await get_retriever().retrieve(req.text)
    return {
        "retrieval_quality_score": quality,
        "chunks": [c.model_dump() for c in chunks],
    }


@app.post("/tickets/process")
async def endpoint_process(req: ProcessTicketRequest) -> EventSourceResponse:
    """Stream the full pipeline over SSE.

    Event sequence:
    - `classification` — JSON ClassificationResult
    - `retrieved` — JSON list of RetrievedChunk
    - `token` — raw string tokens as the generator emits them
    - `guardrails` — JSON GuardrailsResult (may include revised_response)
    - `final` — JSON ExplanationResponse (decision, confidence, explanation)
    - `done` — end marker
    """
    ticket = Ticket(
        id=req.ticket_id or str(uuid.uuid4()),
        text=req.text,
        customer_id=req.customer_id,
        channel=req.channel,
    )

    async def event_stream() -> AsyncIterator[dict]:
        state = PipelineState(ticket=ticket)
        # 1. classify
        state.classification = await classifier.classify(ticket)
        yield {"event": "classification", "data": state.classification.model_dump_json()}

        # 2. router short-circuit check
        from backend.pipeline.graph import _router_escalation_reason

        reason = _router_escalation_reason(state)
        if reason:
            state.escalation_reason = reason
            state.decision = Decision.ESCALATE

        # 3. retrieve + generate + guardrails only if not short-circuited
        if not state.escalation_reason:
            chunks, quality = await get_retriever().retrieve(ticket.text, ticket.id)
            state.retrieved_chunks = chunks
            state.retrieval_quality_score = quality
            yield {
                "event": "retrieved",
                "data": json.dumps([c.model_dump() for c in chunks]),
            }

            # 4. stream generator tokens
            buffer: list[str] = []
            async for token in generator.agenerate_stream(
                ticket, state.retrieved_chunks, state.classification
            ):
                buffer.append(token)
                yield {"event": "token", "data": token}
            state.generated_response = "".join(buffer).strip() or "(empty response)"

            # 5. guardrails
            gr = await guardrails.check(state.generated_response, ticket, state.retrieved_chunks)
            state.guardrails_result = gr
            if gr.revised_response:
                state.generated_response = gr.revised_response
            yield {"event": "guardrails", "data": gr.model_dump_json()}

        # 6. decide + explanation
        state = await escalation.score_and_decide(state)

        # persist + schedule background eval
        await _persist_ticket(state)
        asyncio.create_task(_background_eval(state))

        final = ExplanationResponse(
            ticket_id=ticket.id,
            classification=state.classification,
            retrieved_chunks=state.retrieved_chunks,
            confidence_score=state.confidence_score,
            decision=state.decision,
            escalation_reason=state.escalation_reason,
            explanation=state.explanation,
            generated_response=state.generated_response,
            grounding_score=state.grounding_score,
            guardrails_flags=state.guardrails_result.flags if state.guardrails_result else [],
        )
        yield {"event": "final", "data": final.model_dump_json()}
        yield {"event": "done", "data": "1"}

    return EventSourceResponse(event_stream())


@app.get("/tickets/queue")
async def endpoint_queue(status: str | None = None, limit: int = 50) -> list[dict]:
    async with session_scope() as session:
        q = select(TicketRecord).order_by(TicketRecord.created_at.desc()).limit(limit)
        if status:
            q = q.where(TicketRecord.status == status)
        rows = (await session.execute(q)).scalars().all()
    return [
        {
            "id": r.id,
            "customer_id": r.customer_id,
            "text": r.text,
            "status": r.status,
            "decision": r.decision,
            "confidence_score": r.confidence_score,
            "escalation_reason": r.escalation_reason,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@app.get("/tickets/{ticket_id}/explanation")
async def endpoint_explanation(ticket_id: str) -> dict:
    async with session_scope() as session:
        row = (
            await session.execute(select(TicketRecord).where(TicketRecord.id == ticket_id))
        ).scalars().first()
    if not row:
        raise HTTPException(status_code=404, detail="ticket not found")
    payload = dict(row.pipeline_state or {})
    # Project a compact, front-end-friendly shape on top of the raw state.
    return {
        "ticket_id": ticket_id,
        "decision": row.decision,
        "confidence_score": row.confidence_score,
        "escalation_reason": row.escalation_reason,
        "explanation": payload.get("explanation", ""),
        "classification": payload.get("classification"),
        "retrieved_chunks": payload.get("retrieved_chunks", []),
        "generated_response": payload.get("generated_response", ""),
        "guardrails_flags": (payload.get("guardrails_result") or {}).get("flags", []),
        "grounding_score": payload.get("grounding_score", 0.0),
    }


@app.post("/tickets/{ticket_id}/feedback")
async def endpoint_feedback(ticket_id: str, body: FeedbackRequest) -> dict:
    suggestion: str | None = None
    async with session_scope() as session:
        row = (
            await session.execute(select(TicketRecord).where(TicketRecord.id == ticket_id))
        ).scalars().first()
        if row and row.pipeline_state:
            suggestion = row.pipeline_state.get("generated_response")
    fb = await feedback_eval.record_feedback(
        ticket_id=ticket_id,
        action=body.action,
        edited_response=body.edited_response,
        agent_id=body.agent_id,
        escalation_confirmed=body.escalation_confirmed,
        suggestion=suggestion,
    )
    return fb.model_dump(mode="json")


# ---------------------------------------------------------------------------
# Ingestion
# ---------------------------------------------------------------------------
@app.post("/ingest/knowledge-base")
async def endpoint_ingest() -> dict:
    summary = await asyncio.to_thread(build_or_refresh_index)
    # rebuild the retriever's in-memory indexes
    get_retriever().build()
    return {"indexed": summary}


# ---------------------------------------------------------------------------
# Eval endpoints
# ---------------------------------------------------------------------------
@app.get("/eval/scores")
async def eval_scores(limit: int = 50, offset: int = 0) -> list[dict]:
    async with session_scope() as session:
        rows = (
            await session.execute(
                select(EvalScoreRecord).order_by(EvalScoreRecord.timestamp.desc()).offset(offset).limit(limit)
            )
        ).scalars().all()
    return [
        {
            "ticket_id": r.ticket_id,
            "timestamp": r.timestamp.isoformat(),
            "grounding": r.grounding_score,
            "completeness": r.completeness_score,
            "tone": r.tone_score,
            "coherence": r.coherence_score,
            "overall": r.overall_score,
            "faithfulness": r.faithfulness,
            "answer_relevancy": r.answer_relevancy,
            "context_precision": r.context_precision,
            "context_recall": r.context_recall,
            "flags": r.judge_flags,
            "confidence": r.confidence_score,
        }
        for r in rows
    ]


@app.get("/eval/scores/trends")
async def eval_scores_trends(days: int = 14) -> list[dict]:
    start = datetime.now(timezone.utc) - timedelta(days=days)
    async with session_scope() as session:
        rows = (
            await session.execute(
                select(EvalScoreRecord).where(EvalScoreRecord.timestamp >= start)
            )
        ).scalars().all()
    buckets: dict[str, list[EvalScoreRecord]] = defaultdict(list)
    for r in rows:
        buckets[r.timestamp.date().isoformat()].append(r)
    out = []
    for day, items in sorted(buckets.items()):
        n = len(items)
        out.append(
            {
                "date": day,
                "n": n,
                "overall": sum(i.overall_score for i in items) / n,
                "grounding": sum(i.grounding_score for i in items) / n,
                "faithfulness": sum(i.faithfulness for i in items) / n,
                "answer_relevancy": sum(i.answer_relevancy for i in items) / n,
            }
        )
    return out


@app.post("/eval/judge")
async def eval_judge_endpoint(req: JudgeRequest) -> dict:
    return await judge(
        ticket_text=req.ticket_text,
        response=req.response,
        chunks=req.retrieved_chunks,
        urgency=req.urgency,
        sentiment=req.sentiment,
        ticket_id=req.ticket_id,
    )


@app.post("/eval/re-evaluate")
async def eval_reevaluate(ticket_id: str) -> dict:
    async with session_scope() as session:
        row = (
            await session.execute(select(TicketRecord).where(TicketRecord.id == ticket_id))
        ).scalars().first()
    if not row:
        raise HTTPException(status_code=404, detail="ticket not found")
    state = PipelineState.model_validate(row.pipeline_state)
    await _background_eval(state)
    return {"ok": True, "ticket_id": ticket_id}


@app.get("/eval/golden-dataset")
async def eval_golden_dataset_meta() -> dict:
    entries = golden_dataset.load_entries()
    by_cat: dict[str, int] = defaultdict(int)
    for e in entries:
        by_cat[e.category] += 1
    return {
        "total": len(entries),
        "by_category": dict(by_cat),
        "entries": [
            {"id": e.id, "category": e.category, "expected_decision": e.expected_decision}
            for e in entries[:20]
        ],
    }


@app.post("/eval/golden-dataset/run")
async def eval_golden_dataset_run(
    limit: int | None = None,
    category: str | None = None,
    threshold: float = 0.65,
) -> dict:
    return await golden_dataset.run(limit=limit, category=category, pass_threshold=threshold)


@app.get("/eval/feedback/stats")
async def eval_feedback_stats() -> dict:
    return await feedback_eval.aggregate_stats()


@app.get("/eval/feedback/trends")
async def eval_feedback_trends(days: int = 14) -> list[dict]:
    return await feedback_eval.feedback_trends(days=days)


@app.get("/eval/low-scoring")
async def eval_low_scoring(limit: int = 20, threshold: float = 0.55) -> list[dict]:
    return await feedback_eval.low_scoring_candidates(limit=limit, threshold=threshold)


@app.get("/eval/calibration")
async def eval_calibration(limit: int = 500) -> list[dict]:
    async with session_scope() as session:
        rows = (
            await session.execute(
                select(EvalScoreRecord).order_by(EvalScoreRecord.timestamp.desc()).limit(limit)
            )
        ).scalars().all()
    return [
        {"confidence": r.confidence_score, "overall": r.overall_score, "ticket_id": r.ticket_id}
        for r in rows
    ]


@app.get("/eval/escalation-confusion")
async def eval_escalation_confusion() -> dict:
    return await system_eval.confusion_matrix()


# ---------------------------------------------------------------------------
# Ensure process endpoint can be called without explicit JSON when frontend
# sends form-encoded body — just a defensive 422 hook.
# ---------------------------------------------------------------------------
@app.exception_handler(HTTPException)
async def _http_error_handler(_: object, exc: HTTPException):  # pragma: no cover
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
