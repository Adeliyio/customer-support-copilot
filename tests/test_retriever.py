import pytest

from backend.agents.retriever import Retriever
from backend.data.ingest import DocChunk


@pytest.mark.asyncio
async def test_retriever_returns_topk(monkeypatch):
    # Hand-craft a tiny corpus so we don't depend on Chroma state.
    corpus = [
        DocChunk(doc_id="a-0", title="refund policy", text="Refunds are processed in 5 to 7 business days."),
        DocChunk(doc_id="b-0", title="shipping", text="Domestic orders ship via UPS Ground in 3-5 days."),
        DocChunk(doc_id="c-0", title="account", text="Password reset links expire after 60 minutes."),
    ]
    r = Retriever()
    r.build(chunks=corpus)

    chunks, quality = await r.retrieve("how long does a refund take")
    assert chunks
    assert chunks[0].doc_id == "a-0"
    assert 0.0 <= quality <= 1.0
