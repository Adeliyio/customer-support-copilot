"""Generate synthetic tickets using Llama 3.2 1B.

The project ships with a hand-curated fixture dataset so the system can be
demo'd without running this. This script is provided so the dataset can
be expanded to 200+ entries on demand.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import get_settings  # noqa: E402
from backend.llm.ollama_client import get_ollama_client  # noqa: E402


CATEGORIES = [
    "billing", "technical", "account", "shipping",
    "complaint", "refund", "abuse", "ambiguous",
]


SYSTEM_PROMPT = (
    "You generate REALISTIC customer-support tickets for a SaaS e-commerce company. "
    "Return ONLY JSON of shape: {\"text\": <ticket body>, \"resolved_response\": <ideal agent reply>}. "
    "Keep tickets short (1-3 sentences) and varied in tone."
)


async def _generate_one(category: str, seed: int) -> dict | None:
    user = (
        f"Category: {category}. Seed: {seed}. Write a realistic ticket + an ideal agent "
        "response grounded in the following policies: refund window is 30 days; accounts lock "
        "after 5 failed logins for 30 min; shipping is 3-5 business days US / 7-14 international; "
        "Starter $9, Pro $29, Business $79; abusive tickets must be escalated."
    )
    client = get_ollama_client()
    raw = await client.generate(user, system=SYSTEM_PROMPT, json_mode=True, temperature=0.7, max_tokens=400)
    try:
        data = json.loads(raw)
        if "text" in data and "resolved_response" in data:
            return data
    except Exception:
        return None
    return None


async def main(count: int, out_path: Path, seed: int) -> None:
    random.seed(seed)
    out: list[dict] = []
    for i in range(count):
        category = random.choice(CATEGORIES)
        row = await _generate_one(category, seed + i)
        if row is None:
            continue
        out.append({
            "id": f"syn-{i:04d}",
            "category": category,
            **row,
        })
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {len(out)} tickets -> {out_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--out",
        type=Path,
        default=get_settings().tickets_dir / "dataset.json",
    )
    args = parser.parse_args()
    asyncio.run(main(args.count, args.out, args.seed))
