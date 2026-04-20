"""Versioned Jinja2 prompt templates.

Prompts are loaded at import time via `PromptRegistry` so callers never
build prompt strings inline in business logic. Each template is versioned
via the filename (e.g. `classifier_v1.j2`).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

PROMPTS_DIR = Path(__file__).parent


@lru_cache(maxsize=1)
def _env() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(PROMPTS_DIR)),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )


def render(name: str, /, **ctx) -> str:
    """Render prompt template `name` (without extension) with `ctx`."""
    template = _env().get_template(f"{name}.j2")
    return template.render(**ctx)


PROMPT_VERSION = "v1"
