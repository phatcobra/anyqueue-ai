"""Check the local handler or opt into one HTTPS POST to an approved host."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from contextlib import closing
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from typing import TypedDict
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
MAX_RESPONSE_BYTES = 64 * 1024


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
        if data.get("statusCode") != 200:
            raise ValueError("handler reported failure")
        data = json.loads(data["body"])
    processed = data.get("processed", [])
    if data.get("pack") != SAMPLE["pack"] or data.get("summary", {}).get("items") != len(SAMPLE["items"]):
        raise ValueError("unexpected pack or batch summary")
    if [p["item_id"] for p in processed] != [p["id"] for p in SAMPLE["items"]]:
        raise ValueError("unexpected item IDs")
    if processed[1]["decision"] != "review" or "low-confidence" not in processed[1]["review_reasons"]:
        raise ValueError("expected the unclear item to land in the review queue")
    return data


def trusted_endpoint(url: str, trusted_host: str) -> tuple[str, str]:
    """Validate before opening a connection. Never infer the allowlist from the URL."""
    if not url.isascii() or not url.isprintable() or not trusted_host.isascii():
        raise ValueError("expected plain ASCII configuration")
    host = trusted_host.lower()
    labels = host.split(".")
    if len(host) > 253 or len(labels) < 2 or not labels[-1].isalpha():
        raise ValueError("expected a DNS name")
    for label in labels:
        if not re.fullmatch(r"[a-z0-9-]{1,63}", label) or label.startswith("-") or label.endswith("-"):
            raise ValueError("invalid DNS label")
    parts = urlsplit(url)
    if not url.startswith("https://") or parts.netloc.lower() not in (host, host + ":443"):
        raise ValueError("expected the approved HTTPS origin")
    path = parts.path or "/"
    if "?" in url or "#" in url or not re.fullmatch(r"/[a-zA-Z0-9./_~-]*", path):
        raise ValueError("expected a simple path without parameters")
    if "//" in path or any(segment in (".", "..") for segment in path.split("/")):
        raise ValueError("ambiguous path")
    return host, path


def check_remote(host: str, path: str) -> None:
    """Use default TLS certificate checks. Never follow Location headers."""
    with closing(HTTPSConnection(host, port=443, timeout=30)) as conn:
        conn.request(
            "POST", path, body=json.dumps(SAMPLE).encode(), headers={"Content-Type": "application/json"}
        )
        with conn.getresponse() as response:
            if response.status != 200:
                raise ValueError("expected HTTP 200")
            body = response.read(MAX_RESPONSE_BYTES + 1)
            if len(body) > MAX_RESPONSE_BYTES:
                raise ValueError("oversized response")
            verify(body.decode())


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--live", action="store_true", help="check the deployed endpoint instead of the local handler"
    )
    args = parser.parse_args(argv)
    if args.live:
        try:
            host, path = trusted_endpoint(
                os.getenv("ANYQUEUE_FUNCTION_URL", ""), os.getenv("ANYQUEUE_TRUSTED_HOST", "")
            )
        except ValueError:
            print("LIVE PROOF: BLOCKED — check ANYQUEUE_FUNCTION_URL and ANYQUEUE_TRUSTED_HOST.")
            return 2
        try:
            check_remote(host, path)
        except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError, RecursionError):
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
