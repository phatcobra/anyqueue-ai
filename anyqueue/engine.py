"""The AnyQueue engine — identical code for every domain pack.

Pipeline per item:
  ingest -> classify + prioritise (rules router) -> extract key fields
  -> check pack policy rules -> draft next action -> decide:
  AUTO (confident, no policy flags) or REVIEW (low confidence or any
  policy flag — the engine never auto-closes those) -> audit log entry.

The engine ignores any ``ground_truth`` key on input items; that key
only exists on the synthetic gold datasets for scoring.
"""
from __future__ import annotations

import csv
import io
import json
import re

from .router import ModelRouter

REVIEW_BELOW_CONFIDENCE = 0.65


def load_items(path):
    """Ingest items from a .jsonl or .csv file."""
    path = str(path)
    if path.endswith(".jsonl"):
        with open(path, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]
    if path.endswith(".csv"):
        with open(path, encoding="utf-8", newline="") as fh:
            items = []
            for row in csv.DictReader(fh):
                item = dict(row)
                if item.get("fields"):
                    item["fields"] = json.loads(item["fields"])
                items.append(item)
            return items
    raise ValueError(f"unsupported ingest format: {path}")


def items_from_csv_text(text):
    return load_items_from_rows(csv.DictReader(io.StringIO(text)))


def load_items_from_rows(rows):
    items = []
    for row in rows:
        item = dict(row)
        if item.get("fields"):
            item["fields"] = json.loads(item["fields"])
        items.append(item)
    return items


def extract_fields(item, pack):
    """Regex field extraction declared by the pack."""
    text = item.get("text") or ""
    extracted = {}
    for name, pattern in pack.get("extractors", {}).items():
        match = re.search(pattern, text)
        extracted[name] = match.group(0) if match else None
    return extracted


def check_policy(item, pack, seen_dedup_keys):
    """Evaluate the pack's policy rules. Returns a list of flag names."""
    flags = []
    text = (item.get("text") or "").lower()
    fields = item.get("fields") or {}
    for rule in pack.get("policy_rules", []):
        kind = rule["type"]
        hit = False
        if kind == "keyword":
            hit = any(term.lower() in text for term in rule["terms"])
        elif kind == "field_gt":
            value = fields.get(rule["field"])
            hit = isinstance(value, (int, float)) and value > rule["threshold"]
        elif kind == "field_missing":
            value = fields.get(rule["field"])
            hit = value is None or value == ""
        elif kind == "field_true":
            hit = fields.get(rule["field"]) is True
        elif kind == "duplicate":
            key = item.get("dedup_key")
            if key:
                hit = key in seen_dedup_keys
                seen_dedup_keys.add(key)
        else:  # pragma: no cover
            raise ValueError(f"unknown policy rule type: {kind}")
        if hit:
            flags.append(rule["flag"])
    return flags


def draft_next_action(pack, category, item, extracted):
    spec = pack["categories"][category]
    template = spec["next_action"]
    context = {**(item.get("fields") or {}), **extracted, "id": item.get("id")}
    try:
        return template.format(**{k: (v if v is not None else "n/a") for k, v in context.items()})
    except (KeyError, IndexError):
        return template


class Engine:
    """One engine instance routes every pack through the same code."""

    def __init__(self, router=None):
        self.router = router or ModelRouter()
        self.audit_log = []

    def process_item(self, item, pack, mode="router", seen_dedup_keys=None, seq=0):
        if seen_dedup_keys is None:
            seen_dedup_keys = set()
        clean = {k: v for k, v in item.items() if k != "ground_truth"}
        result = self.router.classify(clean, pack, mode=mode)
        extracted = extract_fields(clean, pack)
        flags = check_policy(clean, pack, seen_dedup_keys)
        category = result["category"]
        review_reasons = []
        if result["confidence"] < REVIEW_BELOW_CONFIDENCE:
            review_reasons.append("low-confidence")
        if flags:
            review_reasons.append("policy-flagged")
        decision = "review" if review_reasons else "auto"
        processed = {
            "item_id": item.get("id"),
            "pack": pack["_name"],
            "category": category,
            "priority": result["priority"],
            "confidence": result["confidence"],
            "tiers_used": result["tiers_used"],
            "escalated": result["escalated"],
            "cost": result["cost"],
            "latency_ms": result["latency_ms"],
            "extracted": extracted,
            "policy_flags": flags,
            "owner": pack["categories"][category]["owner"],
            "next_action_draft": draft_next_action(pack, category, clean, extracted),
            "decision": decision,
            "review_reasons": review_reasons,
        }
        self.audit_log.append({
            "seq": seq,
            "item_id": processed["item_id"],
            "pack": processed["pack"],
            "category": category,
            "priority": processed["priority"],
            "confidence": processed["confidence"],
            "tiers_used": result["tiers_used"],
            "policy_flags": flags,
            "decision": decision,
            "evidence": {
                "extracted": extracted,
                "review_reasons": review_reasons,
            },
        })
        return processed

    def process_batch(self, items, pack, mode="router"):
        seen: set[str] = set()
        return [
            self.process_item(item, pack, mode=mode, seen_dedup_keys=seen, seq=i)
            for i, item in enumerate(items)
        ]


def summarize(processed):
    total = len(processed)
    review = sum(1 for p in processed if p["decision"] == "review")
    return {
        "items": total,
        "auto": total - review,
        "review": review,
        "review_rate": round(review / total, 4) if total else 0.0,
        "total_cost": round(sum(p["cost"] for p in processed), 4),
        "avg_latency_ms": round(sum(p["latency_ms"] for p in processed) / total, 4) if total else 0.0,
        "escalated": sum(1 for p in processed if p["escalated"]),
    }
