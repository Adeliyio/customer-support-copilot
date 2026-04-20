from backend.agents.escalation import compute_confidence, decide
from backend.models.schemas import (
    ClassificationResult,
    Decision,
    GuardrailsResult,
    PipelineState,
    Ticket,
)


def test_confidence_weights_sum_to_one():
    c = compute_confidence(1.0, 1.0, 1.0)
    assert abs(c - 1.0) < 1e-6


def test_decide_escalates_on_low_confidence():
    state = PipelineState(ticket=Ticket(id="t", text="x"))
    state.confidence_score = 0.2
    state.classification = ClassificationResult(
        intents=["billing"], urgency="low", sentiment=0.0, classifier_confidence=0.2
    )
    d, reason = decide(state)
    assert d is Decision.ESCALATE
    assert "low_confidence" in reason


def test_decide_escalates_on_high_urgency():
    state = PipelineState(ticket=Ticket(id="t", text="x"))
    state.confidence_score = 0.9
    state.classification = ClassificationResult(
        intents=["technical"], urgency="critical", sentiment=0.0, classifier_confidence=0.9
    )
    d, _ = decide(state)
    assert d is Decision.ESCALATE


def test_decide_suggest_when_healthy():
    state = PipelineState(ticket=Ticket(id="t", text="x"))
    state.confidence_score = 0.9
    state.classification = ClassificationResult(
        intents=["billing"], urgency="low", sentiment=0.0, classifier_confidence=0.9
    )
    state.guardrails_result = GuardrailsResult(safe=True, flags=[])
    d, _ = decide(state)
    assert d is Decision.SUGGEST
