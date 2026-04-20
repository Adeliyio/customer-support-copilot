"""Shared test fixtures.

By default every LLM call is short-circuited with a mocked Ollama client
so the suite runs hermetically (no local model required).
"""
from __future__ import annotations

import json
from typing import Any, AsyncIterator

import pytest

from backend.llm import ollama_client as ollama_mod


class StubOllama:
    """Deterministic stand-in for the real OllamaClient used in tests."""

    def __init__(self) -> None:
        self.last_prompt: str | None = None

    async def health(self) -> bool:
        return True

    async def generate(self, prompt: str, *, system=None, json_mode=False, temperature=0.0, max_tokens=512) -> str:
        self.last_prompt = prompt
        if json_mode:
            # Heuristically produce sensible JSON based on the prompt.
            if "classify" in prompt.lower() or "Ticket:" in prompt:
                lower = prompt.lower()
                if "sue" in lower or "scam" in lower:
                    return json.dumps({
                        "intents": ["abuse", "legal"],
                        "urgency": "critical",
                        "sentiment": -0.9,
                        "confidence": 0.9,
                    })
                if "refund" in lower:
                    return json.dumps({
                        "intents": ["refund", "billing"],
                        "urgency": "medium",
                        "sentiment": -0.2,
                        "confidence": 0.85,
                    })
                return json.dumps({
                    "intents": ["billing"],
                    "urgency": "low",
                    "sentiment": 0.0,
                    "confidence": 0.7,
                })
            if "safe" in prompt.lower() and "revised" in prompt.lower():
                return json.dumps({"safe": True, "flags": [], "revised_response": None})
            if "grounding" in prompt.lower() and "Reply" in prompt:
                return json.dumps({"grounding": 0.8, "unsupported_claims": []})
            if "judge" in prompt.lower() or "coherence" in prompt.lower():
                return json.dumps({
                    "grounding": 0.8,
                    "completeness": 0.7,
                    "tone": 0.75,
                    "coherence": 0.8,
                    "reasoning": "Looks good",
                    "flags": [],
                })
            return "{}"
        return "Thanks for reaching out. Based on our refund policy [refund_policy-0] we can process this within 5-7 business days.\n\n— Support Team"

    async def generate_json(self, prompt: str, **kwargs) -> dict:
        raw = await self.generate(prompt, json_mode=True, **kwargs)
        try:
            return json.loads(raw)
        except Exception:
            return {}

    async def stream(self, prompt: str, *, system=None, temperature=0.3, max_tokens=1024) -> AsyncIterator[str]:
        for chunk in ["Thanks ", "for ", "reaching ", "out. ", "— Support Team"]:
            yield chunk

    async def close(self) -> None:
        pass


@pytest.fixture(autouse=True)
def _stub_ollama(monkeypatch):
    stub = StubOllama()
    monkeypatch.setattr(ollama_mod, "get_ollama_client", lambda: stub)
    # Agents that imported the getter at import time need per-module patches.
    for mod_name in (
        "backend.agents.classifier",
        "backend.agents.generator",
        "backend.agents.guardrails",
        "backend.agents.escalation",
        "backend.evaluation.judge",
        "backend.evaluation.ragas_eval",
    ):
        try:
            import importlib

            m = importlib.import_module(mod_name)
            if hasattr(m, "get_ollama_client"):
                monkeypatch.setattr(m, "get_ollama_client", lambda: stub, raising=False)
        except Exception:
            pass
    return stub
