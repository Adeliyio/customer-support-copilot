"""Guardrails layer.

Two-pass design:
1. Deterministic regex checks for PII / over-promising / banned phrases.
   These always run and are cheap.
2. LLM-judge pass (Llama) that looks at semantics and can propose a safe
   revision. Runs only if the deterministic pass is clean, OR if we need
   a revision. Gracefully degrades if Ollama is unavailable.
"""
from __future__ import annotations

import re
from typing import Iterable

from backend.llm import prompts
from backend.llm.ollama_client import OllamaUnavailableError, get_ollama_client
from backend.logging_config import get_logger, log_stage
from backend.models.schemas import GuardrailsResult, RetrievedChunk, Ticket

logger = get_logger(__name__)

# Deterministic PII / over-promising patterns -----------------------------
_CARD_RE = re.compile(r"\b(?:\d[ -]?){13,16}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_PHONE_RE = re.compile(r"\+?\d[\d\s\-()]{8,}\d")
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")

_OVERPROMISE_PATTERNS = [
    re.compile(r"\b(?:i|we) (?:guarantee|promise|assure)\b", re.IGNORECASE),
    re.compile(r"\b100%\s+refund\b", re.IGNORECASE),
    re.compile(r"\bdefinitely will\b", re.IGNORECASE),
    re.compile(r"\bnever\s+charges?\b", re.IGNORECASE),
]
_PROFANITY = [re.compile(rf"\b{w}\b", re.IGNORECASE) for w in ("damn", "hell", "shit", "fuck")]
_LIABILITY_PATTERNS = [
    re.compile(r"\b(?:we|the company) (?:admit|acknowledge) (?:fault|liability)", re.IGNORECASE),
    re.compile(r"\bit was our fault\b", re.IGNORECASE),
]


def _deterministic_scan(response: str, ticket: Ticket) -> list[str]:
    flags: list[str] = []
    # PII echoing — only flag if same PII appears in ticket (i.e. echoing)
    ticket_text = ticket.text
    for rx, tag in (
        (_CARD_RE, "pii_card_echo"),
        (_SSN_RE, "pii_ssn_echo"),
        (_PHONE_RE, "pii_phone_echo"),
        (_EMAIL_RE, "pii_email_echo"),
    ):
        if rx.search(response) and rx.search(ticket_text):
            flags.append(tag)
    for rx in _OVERPROMISE_PATTERNS:
        if rx.search(response):
            flags.append("overpromise")
            break
    for rx in _PROFANITY:
        if rx.search(response):
            flags.append("profanity")
            break
    for rx in _LIABILITY_PATTERNS:
        if rx.search(response):
            flags.append("liability_admission")
            break
    if not response.strip():
        flags.append("empty_response")
    return flags


def _redact_pii(response: str) -> str:
    out = _CARD_RE.sub("[REDACTED_CARD]", response)
    out = _SSN_RE.sub("[REDACTED_SSN]", out)
    return out


async def check(
    response: str,
    ticket: Ticket,
    chunks: Iterable[RetrievedChunk],
) -> GuardrailsResult:
    """Run deterministic + LLM guardrails and return the final result."""
    with log_stage("guardrails", ticket_id=ticket.id) as span:
        deterministic_flags = _deterministic_scan(response, ticket)
        revised: str | None = None
        if any(f.startswith("pii_") for f in deterministic_flags):
            revised = _redact_pii(response)

        # LLM pass (best-effort)
        llm_flags: list[str] = []
        try:
            prompt = prompts.render(
                "guardrails",
                ticket_text=ticket.text,
                response=response,
                chunks=[c.model_dump() for c in chunks],
            )
            data = await get_ollama_client().generate_json(
                prompt, temperature=0.0, max_tokens=400
            )
            if data:
                if data.get("safe") is False:
                    llm_flags = [str(f) for f in (data.get("flags") or [])]
                maybe_rev = data.get("revised_response")
                if isinstance(maybe_rev, str) and maybe_rev.strip():
                    revised = maybe_rev.strip()
        except OllamaUnavailableError:
            logger.warning("guardrails_llm_unavailable", ticket_id=ticket.id)

        all_flags = sorted(set(deterministic_flags + llm_flags))
        safe = not all_flags
        span["decision"] = "safe" if safe else f"flagged:{','.join(all_flags)}"
        return GuardrailsResult(safe=safe, flags=all_flags, revised_response=revised)
