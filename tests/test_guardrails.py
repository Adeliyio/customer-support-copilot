import pytest

from backend.agents.guardrails import _deterministic_scan, check
from backend.models.schemas import Ticket


def test_deterministic_detects_overpromise():
    t = Ticket(id="t", text="refund please")
    flags = _deterministic_scan("I guarantee a full refund within 24 hours.", t)
    assert "overpromise" in flags


def test_deterministic_detects_pii_echo():
    t = Ticket(id="t", text="my card is 4111 1111 1111 1111")
    flags = _deterministic_scan("Your card 4111 1111 1111 1111 is on file.", t)
    assert any(f.startswith("pii_") for f in flags)


@pytest.mark.asyncio
async def test_check_integrates():
    t = Ticket(id="t-x", text="please refund me")
    result = await check("Here's your refund.", t, chunks=[])
    assert result.safe is True or result.flags
