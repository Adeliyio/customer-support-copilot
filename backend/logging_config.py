"""Structured JSON logging, ready for OTEL/LangSmith/Phoenix export.

Every log line carries `ticket_id`, `stage`, `latency_ms`, and `decision`
when available. Single-line JSON so it ships cleanly to any log aggregator.
"""
from __future__ import annotations

import logging
import sys
import time
from contextlib import contextmanager
from typing import Any

import structlog

_configured = False


def configure_logging(level: str = "INFO") -> None:
    global _configured
    if _configured:
        return
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, level.upper(), logging.INFO),
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, level.upper(), logging.INFO)
        ),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
    _configured = True


def get_logger(name: str | None = None) -> Any:
    configure_logging()
    return structlog.get_logger(name) if name else structlog.get_logger()


@contextmanager
def log_stage(stage: str, **context: Any):
    """Context manager that logs stage entry/exit with latency.

    Usage:
        with log_stage("classifier", ticket_id=ticket.id) as span:
            ...
            span["decision"] = "ok"
    """
    logger = get_logger()
    start = time.perf_counter()
    span: dict[str, Any] = dict(context)
    span["stage"] = stage
    try:
        yield span
        latency_ms = (time.perf_counter() - start) * 1000
        logger.info("stage_complete", latency_ms=round(latency_ms, 2), **span)
    except Exception as exc:  # pragma: no cover — defensive
        latency_ms = (time.perf_counter() - start) * 1000
        logger.error(
            "stage_failed",
            latency_ms=round(latency_ms, 2),
            error=str(exc),
            **span,
        )
        raise
