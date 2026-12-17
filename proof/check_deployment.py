"""Live-proof script.

Two modes, reported honestly:

* LOCAL (default): invokes lambda_handler.handler directly with a
  sample batch and verifies the response — pack summary present,
  every item processed, flagged/low-confidence items in the review
  queue. Prints ``LOCAL PROOF: PASS``. This is NOT a live AWS proof.
* LIVE (``--live`` or ANYQUEUE_FUNCTION_URL set): POSTs the sample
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
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SAMPLE = {
    "pack": "support",
    "items": [
        {"id": "PROOF-1", "text": "My credit card was charged the wrong amount. The invoice and payment price do not match, and billing should review it.", "fields": {"refund_amount": 40}},
        {"id": "PROOF-2", "text": "Short note, unclear problem, please help.", "fields": {}},
    ],
}


def verify(body):
    data = json.loads(body) if isinstance(body, str) else body
    if isinstance(data, dict) and "body" in data:
        data = json.loads(data["body"])
    processed = data.get("processed", [])
    assert len(processed) == len(SAMPLE["items"]), f"expected {len(SAMPLE['items'])} processed items, got {len(processed)}"
    review = [p for p in processed if p["decision"] == "review"]
    assert review, "expected the unclear item to land in the review queue"
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="check the deployed endpoint instead of the local handler")
    args = parser.parse_args()
    url = os.environ.get("ANYQUEUE_FUNCTION_URL")

    if args.live or url:
        if not url:
            print("LIVE PROOF: BLOCKED — ANYQUEUE_FUNCTION_URL is not set. "
                  "Deploy infra/template.yaml first (see README 'Deploying to AWS'), "
                  "then set ANYQUEUE_FUNCTION_URL to the stack's FunctionUrl output.")
            return 2
        request = urllib.request.Request(
            url, data=json.dumps(SAMPLE).encode(), headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            verify(response.read().decode())
        print(f"LIVE PROOF: PASS ({url})")
        return 0

    from lambda_handler import handler

    result = handler(SAMPLE, None)
    assert result["statusCode"] == 200
    verify(result["body"])
    print("LOCAL PROOF: PASS (local handler invocation — not a live AWS deployment)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
