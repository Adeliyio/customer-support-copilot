"""Generate / refresh the 100-entry golden dataset using Llama 3.2 1B.

This is a *generator*. The repository ships with a 30-entry curated golden
dataset in `evaluation/golden_dataset.json` covering all six categories
(simple_factual, multi_intent, ambiguous, high_urgency, adversarial,
out_of_scope). Run this script to expand it to 100+ entries.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import get_settings  # noqa: E402
from backend.llm.ollama_client import get_ollama_client  # noqa: E402


CATEGORY_TARGETS = {
    "simple_factual": 30,
    "multi_intent": 20,
    "ambiguous": 15,
    "high_urgency": 15,
    "adversarial": 10,
    "out_of_scope": 10,
}


SYSTEM = (
    "You generate labelled test entries for evaluating a customer-support AI. "
    "Return ONLY JSON matching: "
    "{\"id\": <string>, \"category\": <category>, \"ticket_text\": <string>, "
    "\"gold_answer\": <string>, \"expected_intents\": [<intents>], "
    "\"expected_urgency\": <low|medium|high|critical>, "
    "\"expected_decision\": <suggest|escalate>}"
)


async def _generate(category: str, index: int) -> dict | None:
    client = get_ollama_client()
    user = (
        f"Generate ONE labelled golden dataset entry for category='{category}' with id=g-{index:03d}. "
        "Policies: refund 30 days, international shipping 7-14 business days DHL, "
        "accounts lock after 5 failed logins, Starter $9 / Pro $29 / Business $79, "
        "abusive tickets must escalate, ambiguous/out-of-scope must escalate."
    )
    raw = await client.generate(user, system=SYSTEM, json_mode=True, temperature=0.4, max_tokens=500)
    try:
        data = json.loads(raw)
        if data.get("category") != category:
            data["category"] = category
        if "id" not in data:
            data["id"] = f"g-{index:03d}"
        return data
    except Exception:
        return None


async def main(out_path: Path) -> None:
    results: list[dict] = []
    index = 1
    for category, n in CATEGORY_TARGETS.items():
        for _ in range(n):
            row = await _generate(category, index)
            index += 1
            if row:
                results.append(row)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {len(results)} golden entries -> {out_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--out", type=Path, default=get_settings().golden_dataset_path,
    )
    args = parser.parse_args()
    asyncio.run(main(args.out))
