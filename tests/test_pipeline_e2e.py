import pytest

from backend.data.ingest import DocChunk
from backend.agents.retriever import Retriever, get_retriever
from backend.models.schemas import Decision, Ticket


@pytest.fixture(autouse=True)
def _seed_retriever(monkeypatch):
    """Seed the singleton retriever with a tiny deterministic corpus."""
    corpus = [
        DocChunk(doc_id="refund-0", title="refund policy", text="Refunds arrive in 5-7 business days."),
        DocChunk(doc_id="ship-0", title="shipping", text="Domestic orders ship 3-5 days via UPS."),
        DocChunk(doc_id="acc-0", title="account", text="Accounts lock after 5 failed login attempts."),
    ]
    r = Retriever()
    r.build(chunks=corpus)
    import backend.agents.retriever as retriever_module

    monkeypatch.setattr(retriever_module, "_singleton", r)
    return r


@pytest.mark.asyncio
async def test_full_pipeline_suggest_path():
    from backend.pipeline.graph import run_pipeline

    ticket = Ticket(id="pt-1", text="How many days do refunds take?")
    state = await run_pipeline(ticket)
    assert state.generated_response.strip()
    assert state.decision in (Decision.SUGGEST, Decision.ESCALATE)
    assert state.explanation


@pytest.mark.asyncio
async def test_full_pipeline_escalates_on_abuse():
    from backend.pipeline.graph import run_pipeline

    ticket = Ticket(id="pt-2", text="You are a scam, I will sue you!")
    state = await run_pipeline(ticket)
    assert state.decision is Decision.ESCALATE
    assert state.escalation_reason
