"""LangGraph agent pipeline.

Router short-circuits on pre-flagged escalations (critical urgency, abuse,
severe distress, low-confidence unknown intent) so we never burn tokens on
tickets that must go straight to a human.
"""
from __future__ import annotations

from typing import Literal

from langgraph.graph import END, StateGraph

from backend.agents import classifier, escalation, generator, guardrails
from backend.agents.retriever import get_retriever
from backend.config import get_settings
from backend.logging_config import get_logger
from backend.models.schemas import (
    Decision,
    PipelineState,
    Ticket,
)

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Node functions (async) — each takes a PipelineState and returns a dict of
# updates. LangGraph handles the merge into the canonical state.
# ---------------------------------------------------------------------------
async def classify_node(state: PipelineState) -> dict:
    result = await classifier.classify(state.ticket)
    return {"classification": result}


def _router_escalation_reason(state: PipelineState) -> str | None:
    s = get_settings()
    cls = state.classification
    if cls is None:
        return None
    if cls.urgency == "critical":
        return "router:critical_urgency"
    if "abuse" in cls.intents or "legal" in cls.intents:
        return "router:abuse_or_legal"
    if cls.sentiment < s.escalation_sentiment_threshold:
        return "router:severe_distress"
    if "unknown" in cls.intents and cls.classifier_confidence < s.escalation_unknown_confidence:
        return "router:unknown_low_confidence"
    return None


async def router_node(state: PipelineState) -> dict:
    reason = _router_escalation_reason(state)
    if reason:
        logger.info("router_short_circuit", ticket_id=state.ticket.id, reason=reason)
        return {"escalation_reason": reason, "decision": Decision.ESCALATE}
    return {}


def router_branch(state: PipelineState) -> Literal["retrieve", "decide"]:
    return "decide" if state.escalation_reason else "retrieve"


async def retrieve_node(state: PipelineState) -> dict:
    retriever = get_retriever()
    chunks, quality = await retriever.retrieve(state.ticket.text, state.ticket.id)
    return {"retrieved_chunks": chunks, "retrieval_quality_score": quality}


async def generate_node(state: PipelineState) -> dict:
    response = await generator.agenerate(
        state.ticket, state.retrieved_chunks, state.classification
    )
    return {"generated_response": response}


async def guardrails_node(state: PipelineState) -> dict:
    result = await guardrails.check(
        state.generated_response, state.ticket, state.retrieved_chunks
    )
    updates: dict = {"guardrails_result": result}
    if result.revised_response:
        updates["generated_response"] = result.revised_response
    return updates


async def decide_node(state: PipelineState) -> dict:
    new_state = await escalation.score_and_decide(state)
    return {
        "grounding_score": new_state.grounding_score,
        "confidence_score": new_state.confidence_score,
        "decision": new_state.decision,
        "escalation_reason": new_state.escalation_reason,
        "explanation": new_state.explanation,
    }


# ---------------------------------------------------------------------------
# Graph assembly
# ---------------------------------------------------------------------------
def build_graph():
    graph = StateGraph(PipelineState)
    graph.add_node("classify", classify_node)
    graph.add_node("router", router_node)
    graph.add_node("retrieve", retrieve_node)
    graph.add_node("generate", generate_node)
    graph.add_node("guardrails", guardrails_node)
    graph.add_node("decide", decide_node)

    graph.set_entry_point("classify")
    graph.add_edge("classify", "router")
    graph.add_conditional_edges(
        "router",
        router_branch,
        {"retrieve": "retrieve", "decide": "decide"},
    )
    graph.add_edge("retrieve", "generate")
    graph.add_edge("generate", "guardrails")
    graph.add_edge("guardrails", "decide")
    graph.add_edge("decide", END)
    return graph.compile()


_compiled = None


def get_pipeline():
    global _compiled
    if _compiled is None:
        _compiled = build_graph()
    return _compiled


async def run_pipeline(ticket: Ticket) -> PipelineState:
    """Run the full graph and return the final PipelineState."""
    pipeline = get_pipeline()
    initial = PipelineState(ticket=ticket)
    result = await pipeline.ainvoke(initial)
    # LangGraph returns a dict-like; coerce back to our pydantic model.
    if isinstance(result, PipelineState):
        return result
    return PipelineState(**result)
