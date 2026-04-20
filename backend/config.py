"""Application settings loaded from environment variables.

All model backends are local-only (Ollama + sentence-transformers + local
cross-encoder). No paid API keys are required for the system to run.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings.

    Designed so every external dependency can be swapped by env var alone,
    which is a hard requirement for a senior-level AI system that must be
    deployable across laptop / staging / production with no code changes.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- LLM (local) -------------------------------------------------
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:1b"
    ollama_timeout_seconds: float = 60.0
    ollama_max_retries: int = 3

    # --- Embeddings + Reranker (local) -------------------------------
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    # --- Vector store ------------------------------------------------
    chroma_persist_dir: str = "./chroma_db"
    kb_collection: str = "knowledge_base"
    past_ticket_collection: str = "past_tickets"

    # --- Persistence -------------------------------------------------
    database_url: str = "sqlite+aiosqlite:///./copilot.db"

    # --- Runtime -----------------------------------------------------
    environment: str = "development"
    log_level: str = "INFO"

    # --- Escalation thresholds (tunable via env) ---------------------
    escalation_confidence_threshold: float = 0.55
    escalation_sentiment_threshold: float = -0.8
    escalation_unknown_confidence: float = 0.4

    # --- Retrieval config --------------------------------------------
    dense_top_k: int = 10
    keyword_top_k: int = 10
    rerank_top_k: int = 5

    # --- Evaluation weights (must sum to 1.0) ------------------------
    judge_weight_grounding: float = 0.35
    judge_weight_completeness: float = 0.25
    judge_weight_tone: float = 0.20
    judge_weight_coherence: float = 0.20

    # --- Optional tracing --------------------------------------------
    langsmith_api_key: str | None = None

    @property
    def project_root(self) -> Path:
        return Path(__file__).resolve().parent.parent

    @property
    def knowledge_base_dir(self) -> Path:
        return self.project_root / "backend" / "data" / "knowledge_base"

    @property
    def tickets_dir(self) -> Path:
        return self.project_root / "backend" / "data" / "tickets"

    @property
    def prompts_dir(self) -> Path:
        return self.project_root / "backend" / "llm" / "prompts"

    @property
    def golden_dataset_path(self) -> Path:
        return self.project_root / "evaluation" / "golden_dataset.json"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings accessor so env is parsed once per process."""
    return Settings()  # type: ignore[call-arg]
