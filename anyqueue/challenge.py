"""Compare two fixed routing modes on public handwritten development cases."""

from __future__ import annotations

import json
from pathlib import Path

from .engine import Engine, load_items
from .packs import PACK_NAMES, load_pack

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "examples" / "unfamiliar.jsonl"
REPORT = ROOT / "eval" / "challenge-results.json"


def _normalized(text: str) -> str:
    return "".join(c for c in text.casefold() if c.isalnum())


def load_cases(path: Path = CASES) -> list[dict]:
    """Reject repeated examples, fixture text and labels passed as inputs."""
    seen_text = {
        _normalized(item["text"])
        for name in PACK_NAMES
        for item in load_items(ROOT / "data" / name / "items.jsonl")
    }
    seen_ids: set[str] = set()
    cases = load_items(path)
    if not cases:
        raise ValueError("empty challenge")
    for case in cases:
        item = case["item"]
        if case["pack"] not in PACK_NAMES or set(item) - {"id", "text", "fields", "dedup_key"}:
            raise ValueError("unexpected pack or input field")
        text = _normalized(item["text"])
        if not text or text in seen_text or item["id"] in seen_ids:
            raise ValueError("empty or repeated challenge item")
        seen_text.add(text)
        seen_ids.add(item["id"])
    return cases


def score(cases: list[dict], mode: str) -> dict:
    rows = []
    for name in PACK_NAMES:
        batch = [c for c in cases if c["pack"] == name]
        if not batch:
            continue
        pack = load_pack(name)
        outputs = Engine().process_batch([c["item"] for c in batch], pack, mode=mode)
        for case, out in zip(batch, outputs, strict=True):
            expected = case["expected"]
            if expected["category"] not in pack["categories"]:
                raise ValueError("unknown expected category")
            rows.append(
                {
                    "id": out["item_id"],
                    "pack": name,
                    "expected": expected["category"],
                    "actual": out["category"],
                    "decision": out["decision"],
                    "expected_flags": sorted(expected["policy_flags"]),
                    "actual_flags": sorted(out["policy_flags"]),
                }
            )
    errors = [r for r in rows if r["expected"] != r["actual"]]
    return {
        "items": len(rows),
        "category_correct": len(rows) - len(errors),
        "exact_policy_matches": sum(r["expected_flags"] == r["actual_flags"] for r in rows),
        "sent_to_review": sum(r["decision"] == "review" for r in rows),
        "category_errors_auto": [r["id"] for r in errors if r["decision"] == "auto"],
        "category_errors_review": [r["id"] for r in errors if r["decision"] == "review"],
        "cases": rows,
    }


def evaluate() -> dict:
    cases = load_cases()
    return {mode: score(cases, mode) for mode in ("single", "router")}


def main() -> None:
    report = evaluate()
    print("Handwritten synthetic development cases, scored separately from generated fixtures.")
    for mode, result in report.items():
        print(
            f"{mode}: {result['category_correct']}/{result['items']} categories correct, "
            f"{result['exact_policy_matches']}/{result['items']} flag sets matched, "
            f"{result['sent_to_review']} sent to review."
        )
        for row in result["cases"]:
            if row["expected"] != row["actual"] or row["expected_flags"] != row["actual_flags"]:
                print(
                    f"  {row['id']} ({row['decision']}) expected {row['expected']} {row['expected_flags']}, "
                    f"received {row['actual']} {row['actual_flags']}"
                )
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
