"""Re-index the KB + past tickets into Chroma.

Usage:
    python -m scripts.seed_kb
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.data.ingest import build_or_refresh_index  # noqa: E402


if __name__ == "__main__":
    summary = build_or_refresh_index()
    print("indexed:", summary)
