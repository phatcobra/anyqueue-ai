"""Command-line demo: run one pack through the engine end to end.

    python -m anyqueue.cli --pack support
    python -m anyqueue.cli --pack invoices --mode single

Writes the full audit log to output/audit-<pack>.json and prints the
batch summary plus the first few human-review items.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .engine import Engine, load_items, summarize
from .packs import load_pack

ROOT = Path(__file__).resolve().parent.parent


def main(argv=None):
    parser = argparse.ArgumentParser(prog="anyqueue")
    parser.add_argument("--pack", required=True, choices=["support", "applications", "invoices"])
    parser.add_argument("--mode", default="router", choices=["router", "single"])
    parser.add_argument("--data", default=None, help="items file (.jsonl/.csv); defaults to the pack dataset")
    args = parser.parse_args(argv)

    pack = load_pack(args.pack)
    data_path = args.data or (ROOT / "data" / args.pack / "items.jsonl")
    items = load_items(data_path)
    engine = Engine()
    processed = engine.process_batch(items, pack, mode=args.mode)
    summary = summarize(processed)

    out_dir = ROOT / "output"
    out_dir.mkdir(exist_ok=True)
    audit_path = out_dir / f"audit-{args.pack}.json"
    audit_path.write_text(json.dumps(engine.audit_log, indent=2) + "\n", encoding="utf-8")

    print(f"pack={args.pack} mode={args.mode} summary={json.dumps(summary)}")
    print(f"audit log -> {audit_path}")
    review = [p for p in processed if p["decision"] == "review"][:3]
    for item in review:
        print(f"REVIEW {item['item_id']}: category={item['category']} reasons={item['review_reasons']} "
              f"flags={item['policy_flags']} draft={item['next_action_draft']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
