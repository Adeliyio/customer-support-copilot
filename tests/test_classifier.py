import pytest

from backend.agents.classifier import _keyword_classify, classify
from backend.models.schemas import Ticket


def test_keyword_fallback_detects_billing_refund():
    result = _keyword_classify("I was charged twice and want a refund")
    assert "billing" in result.intents
    assert "refund" in result.intents
    assert result.urgency in ("low", "medium", "high", "critical")


def test_keyword_fallback_abuse():
    result = _keyword_classify("You are a scam, I'll sue you")
    assert "abuse" in result.intents or "legal" in result.intents


@pytest.mark.asyncio
async def test_classify_returns_validated_result():
    t = Ticket(id="t-x", text="I want a refund for my Pro subscription")
    result = await classify(t)
    assert result.sentiment >= -1.0 and result.sentiment <= 1.0
    assert result.classifier_confidence >= 0.0
    assert result.intents
