"""CLI regression runner for the golden dataset.

Usage:
    python -m evaluation.run_eval
    python -m evaluation.run_eval --limit 10
    python -m evaluation.run_eval --category high_urgency
    python -m evaluation.run_eval --threshold 0.65
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

# Ensure repo root is on sys.path so `backend` and `evaluation` both resolve.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.db.database import init_db  # noqa: E402
from backend.evaluation import golden_dataset  # noqa: E402


async def main(args: argparse.Namespace) -> int:
    await init_db()
    summary = await golden_dataset.run(
        limit=args.limit,
        category=args.category,
        pass_threshold=args.threshold,
    )
    print(json.dumps(summary, indent=2, default=str))
    return 0 if summary.get("pass_rate", 0.0) >= args.threshold else 1


def cli() -> None:
    parser = argparse.ArgumentParser(description="Golden dataset regression runner")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--category", type=str, default=None)
    parser.add_argument("--threshold", type=float, default=0.65)
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main(args)))


if __name__ == "__main__":
    cli()
