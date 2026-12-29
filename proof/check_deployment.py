"""Live-proof script.

Two modes, reported honestly:

* LOCAL (default): invokes lambda_handler.handler directly with a
  sample batch and verifies the response — pack summary present,
  every item processed, flagged/low-confidence items in the review
  queue. Prints ``LOCAL PROOF: PASS``. This is NOT a live AWS proof.
* LIVE (``--live`` and ANYQUEUE_FUNCTION_URL set): POSTs the sample
  batch to the deployed Function URL and verifies the response.
  Prints ``LIVE PROOF: PASS`` only if the deployed endpoint answers
  correctly. If no URL is configured it prints the exact blocker and
  exits non-zero — it never fakes a live pass.

Exit code 0 only when the selected mode passes.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from http.client import HTTPException
from pathlib import Path
from typing import TypedDict

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class SampleBatch(TypedDict):
    pack: str
    items: list[dict]


SAMPLE: SampleBatch = {
    "pack": "support",
    "items": [
        {
            "id": "PROOF-1",
            "text": "My credit card was charged the wrong amount. The invoice and payment price do not match, and billing should review it.",
            "fields": {"refund_amount": 40},
        },
        {"id": "PROOF-2", "text": "Short note, unclear problem, please help.", "fields": {}},
    ],
}


def verify(body):
    data = json.loads(body) if isinstance(body, str) else body
    if isinstance(data, dict) and "body" in data:
        data = json.loads(data["body"])
    processed = data.get("processed", [])
    if data.get("pack") != SAMPLE["pack"] or data.get("summary", {}).get("items") != len(SAMPLE["items"]):
        raise ValueError("unexpected pack or batch summary")
    if [p["item_id"] for p in processed] != [p["id"] for p in SAMPLE["items"]]:
        raise ValueError("unexpected item IDs")
    if processed[1]["decision"] != "review" or "low-confidence" not in processed[1]["review_reasons"]:
        raise ValueError("expected the unclear item to land in the review queue")
    return data


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--live", action="store_true", help="check the deployed endpoint instead of the local handler"
    )
    args = parser.parse_args(argv)
    url = os.environ.get("ANYQUEUE_FUNCTION_URL")

    if args.live:
        if not url or not url.startswith("https://"):
            print("LIVE PROOF: BLOCKED — configure a trusted HTTPS endpoint in ANYQUEUE_FUNCTION_URL.")
            return 2
        try:
            request = urllib.request.Request(
                url, data=json.dumps(SAMPLE).encode(), headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(request, timeout=30) as response:
                verify(response.read().decode())
        except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
            print("LIVE PROOF: FAILED — endpoint unavailable or unexpected response.")
            return 1
        print("LIVE PROOF: PASS")
        return 0

    from lambda_handler import handler

    table = os.environ.pop("AUDIT_TABLE", None)
    try:
        result = handler(SAMPLE, None)
    finally:
        if table is not None:
            os.environ["AUDIT_TABLE"] = table
    if result["statusCode"] != 200:
        raise ValueError("local handler failed")
    verify(result["body"])
    print("LOCAL PROOF: PASS (local handler invocation — not a live AWS deployment)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
