import pytest

from backend.agents.generator import agenerate, agenerate_stream
from backend.models.schemas import RetrievedChunk, Ticket


@pytest.mark.asyncio
async def test_agenerate_returns_nonempty():
    t = Ticket(id="t1", text="I was charged twice, please help.")
    chunks = [RetrievedChunk(doc_id="refund-0", title="refund", text="refund in 5-7 days", score=0.9)]
    out = await agenerate(t, chunks, None)
    assert out.strip()


@pytest.mark.asyncio
async def test_agenerate_stream_yields_tokens():
    t = Ticket(id="t1", text="hello")
    got = []
    async for tok in agenerate_stream(t, [], None):
        got.append(tok)
    assert got  # at least one token
