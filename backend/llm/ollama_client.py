"""Async Ollama client for Llama 3.2 1B.

Features:
- async streaming generation (token-by-token)
- JSON-mode (`format=json`) for structured output
- retry with exponential backoff + jitter
- per-call timeout
- circuit breaker so the pipeline can degrade gracefully to escalation
  when the local model is unavailable
"""
from __future__ import annotations

import asyncio
import json
import random
import time
from dataclasses import dataclass
from typing import Any, AsyncIterator

import httpx

from backend.config import get_settings
from backend.logging_config import get_logger

logger = get_logger(__name__)


class OllamaUnavailableError(RuntimeError):
    """Raised when Ollama cannot be reached or is degraded."""


@dataclass
class CircuitBreaker:
    """Minimal half-open circuit breaker to avoid hammering a dead model."""

    failure_threshold: int = 3
    reset_after_seconds: float = 30.0
    _failures: int = 0
    _opened_at: float | None = None

    def record_success(self) -> None:
        self._failures = 0
        self._opened_at = None

    def record_failure(self) -> None:
        self._failures += 1
        if self._failures >= self.failure_threshold and self._opened_at is None:
            self._opened_at = time.time()

    @property
    def is_open(self) -> bool:
        if self._opened_at is None:
            return False
        if time.time() - self._opened_at > self.reset_after_seconds:
            # half-open: allow a probe
            self._opened_at = None
            self._failures = 0
            return False
        return True


_breaker = CircuitBreaker()

# Process-wide mutex so only ONE Ollama inference runs at a time.
# On CPU, overlapping requests to a 1B model thrash the cache and make
# every call slower. Serialising is strictly faster end-to-end.
_llm_lock = asyncio.Lock()


class OllamaClient:
    """Thin async wrapper over the Ollama HTTP API."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.model = model or settings.ollama_model
        self.timeout = timeout or settings.ollama_timeout_seconds
        self.max_retries = max_retries or settings.ollama_max_retries
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout,
            )
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def health(self) -> bool:
        try:
            client = await self._get_client()
            r = await client.get("/api/tags", timeout=5.0)
            return r.status_code == 200
        except Exception:
            return False

    # ------------------------------------------------------------------
    # Generation (non-streaming)
    # ------------------------------------------------------------------
    async def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        json_mode: bool = False,
        temperature: float = 0.2,
        max_tokens: int = 1024,
    ) -> str:
        """Generate a full completion (awaits until done)."""
        if _breaker.is_open:
            raise OllamaUnavailableError("Ollama circuit breaker open")

        body: dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }
        if system:
            body["system"] = system
        if json_mode:
            body["format"] = "json"

        last_exc: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                client = await self._get_client()
                async with _llm_lock:
                    r = await client.post("/api/generate", json=body)
                r.raise_for_status()
                data = r.json()
                _breaker.record_success()
                return data.get("response", "")
            except Exception as exc:
                last_exc = exc
                backoff = min(2 ** attempt, 8) * (0.5 + random.random())
                logger.warning(
                    "ollama_generate_retry",
                    attempt=attempt,
                    error=str(exc),
                    backoff_s=round(backoff, 2),
                )
                await asyncio.sleep(backoff)
        _breaker.record_failure()
        raise OllamaUnavailableError(
            f"Ollama generate failed after {self.max_retries} attempts: {last_exc}"
        )

    async def generate_json(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 512,
    ) -> dict[str, Any]:
        """Generate and parse a JSON response. Returns {} on parse failure."""
        raw = await self.generate(
            prompt,
            system=system,
            json_mode=True,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            # Attempt a best-effort recovery — slice from first "{" to last "}"
            start = raw.find("{")
            end = raw.rfind("}")
            if start != -1 and end != -1 and end > start:
                try:
                    return json.loads(raw[start : end + 1])
                except json.JSONDecodeError:
                    pass
            logger.warning("ollama_json_parse_failed", raw_preview=raw[:200])
            return {}

    # ------------------------------------------------------------------
    # Streaming
    # ------------------------------------------------------------------
    async def stream(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.3,
        max_tokens: int = 1024,
    ) -> AsyncIterator[str]:
        """Yield response tokens as they arrive from Ollama."""
        if _breaker.is_open:
            raise OllamaUnavailableError("Ollama circuit breaker open")

        body: dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "stream": True,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }
        if system:
            body["system"] = system

        acquired = False
        try:
            client = await self._get_client()
            # Hold the CPU-serialising lock for the whole stream so no other
            # Llama request starts while we are generating.
            await _llm_lock.acquire()
            acquired = True
            async with client.stream("POST", "/api/generate", json=body) as r:
                r.raise_for_status()
                async for line in r.aiter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    token = chunk.get("response", "")
                    if token:
                        yield token
                    if chunk.get("done"):
                        break
            _breaker.record_success()
        except Exception as exc:
            _breaker.record_failure()
            raise OllamaUnavailableError(f"Ollama stream failed: {exc}") from exc
        finally:
            if acquired:
                _llm_lock.release()


_singleton: OllamaClient | None = None


def get_ollama_client() -> OllamaClient:
    global _singleton
    if _singleton is None:
        _singleton = OllamaClient()
    return _singleton
