"""Knowledge-base ingestion + Chroma indexing.

Splits markdown documents into paragraph-sized chunks, embeds with the
local sentence-transformer, and stores them in a persistent Chroma
collection. BM25 index is built in-memory from the same corpus so the
retriever can do hybrid search without a second store.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from backend.config import get_settings
from backend.llm.embeddings import embed
from backend.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class DocChunk:
    doc_id: str
    title: str
    text: str
    source_type: str = "knowledge_base"
    metadata: dict = field(default_factory=dict)


def _split_markdown(text: str) -> list[str]:
    """Paragraph-level splitter: blank lines + hard cap of ~400 tokens per chunk."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    buffer: list[str] = []
    buffer_len = 0
    for p in paragraphs:
        words = p.split()
        if buffer_len + len(words) > 200 and buffer:
            chunks.append("\n\n".join(buffer))
            buffer, buffer_len = [], 0
        buffer.append(p)
        buffer_len += len(words)
    if buffer:
        chunks.append("\n\n".join(buffer))
    return chunks


def load_kb_chunks(kb_dir: Path | None = None) -> list[DocChunk]:
    settings = get_settings()
    kb_dir = kb_dir or settings.knowledge_base_dir
    chunks: list[DocChunk] = []
    if not kb_dir.exists():
        logger.warning("kb_dir_missing", path=str(kb_dir))
        return chunks
    for md_path in sorted(kb_dir.glob("*.md")):
        raw = md_path.read_text(encoding="utf-8")
        title_match = re.search(r"^#\s+(.+)$", raw, flags=re.MULTILINE)
        title = title_match.group(1).strip() if title_match else md_path.stem
        for i, chunk_text in enumerate(_split_markdown(raw)):
            chunks.append(
                DocChunk(
                    doc_id=f"{md_path.stem}-{i}",
                    title=title,
                    text=chunk_text,
                )
            )
    logger.info("kb_chunks_loaded", n=len(chunks))
    return chunks


def load_past_tickets(tickets_dir: Path | None = None) -> list[DocChunk]:
    """Load resolved tickets as retrievable chunks."""
    settings = get_settings()
    tickets_dir = tickets_dir or settings.tickets_dir
    chunks: list[DocChunk] = []
    dataset = tickets_dir / "dataset.json"
    if not dataset.exists():
        return chunks
    data = json.loads(dataset.read_text(encoding="utf-8"))
    for row in data:
        if not row.get("resolved_response"):
            continue
        chunks.append(
            DocChunk(
                doc_id=f"ticket-{row['id']}",
                title=row.get("category", "past ticket"),
                text=f"Q: {row['text']}\nA: {row['resolved_response']}",
                source_type="past_ticket",
            )
        )
    return chunks


def _get_client():
    import chromadb

    settings = get_settings()
    return chromadb.PersistentClient(path=settings.chroma_persist_dir)


def build_or_refresh_index() -> dict:
    """Embed all chunks (KB + past tickets) and upsert into Chroma.

    Returns a summary dict for the API layer.
    """
    settings = get_settings()
    client = _get_client()

    summary: dict = {}

    for collection_name, source_fn in (
        (settings.kb_collection, load_kb_chunks),
        (settings.past_ticket_collection, load_past_tickets),
    ):
        chunks = source_fn()
        # Rebuild cleanly so re-runs are idempotent.
        try:
            client.delete_collection(collection_name)
        except Exception:
            pass
        col = client.get_or_create_collection(collection_name)
        if not chunks:
            summary[collection_name] = 0
            continue
        embeddings = embed([c.text for c in chunks]).tolist()
        col.add(
            ids=[c.doc_id for c in chunks],
            documents=[c.text for c in chunks],
            metadatas=[{"title": c.title, "source_type": c.source_type} for c in chunks],
            embeddings=embeddings,
        )
        summary[collection_name] = len(chunks)

    logger.info("index_built", **summary)
    return summary


def iter_all_chunks() -> Iterable[DocChunk]:
    yield from load_kb_chunks()
    yield from load_past_tickets()
