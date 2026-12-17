"""AWS Lambda entry point (deployed by infra/template.yaml).

Event shape: {"pack": "support", "items": [ ... ]} — items follow the
same schema as the datasets. With no items, the handler runs a small
built-in sample batch so an EventBridge scheduled invocation still
produces audit evidence. Processed audit entries are written to the
DynamoDB table named by the AUDIT_TABLE environment variable when it
is set; without it (local invocation) they are returned in the
response instead. boto3 is imported lazily so local runs and tests
never require it.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from anyqueue.engine import Engine, summarize  # noqa: E402
from anyqueue.packs import load_pack  # noqa: E402

SAMPLE_ITEMS = {
    "support": [
        {"id": "DEMO-1", "text": "My credit card was charged the wrong amount. The invoice and payment price do not match, and billing should review it.", "fields": {"refund_amount": 40}},
        {"id": "DEMO-2", "text": "I get a blank screen with a spinning wheel, the page times out, and the sync never finishes.", "fields": {}},
    ],
}


def _write_audit(entries):
    table_name = os.environ.get("AUDIT_TABLE")
    if not table_name:
        return 0
    import boto3  # local import: only needed inside AWS

    table = boto3.resource("dynamodb").Table(table_name)
    with table.batch_writer() as batch:
        for entry in entries:
            batch.put_item(Item={
                "pk": f"{entry['pack']}#{entry['item_id']}",
                "seq": entry["seq"],
                "entry_json": json.dumps(entry),
            })
    return len(entries)


def handler(event, context=None):
    event = event or {}
    pack_name = event.get("pack", "support")
    pack = load_pack(pack_name)
    items = event.get("items") or SAMPLE_ITEMS.get(pack_name, [])
    engine = Engine()
    processed = engine.process_batch(items, pack, mode=event.get("mode", "router"))
    written = _write_audit(engine.audit_log)
    return {
        "statusCode": 200,
        "body": json.dumps({
            "pack": pack_name,
            "summary": summarize(processed),
            "audit_entries_written": written,
            "processed": processed,
        }),
    }
