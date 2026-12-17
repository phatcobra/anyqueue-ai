"""Eval harness.

Runs the engine over every pack's gold dataset twice — model-router
mode and single-tier (cheap only) mode — and reports, per pack and
overall: classification accuracy, priority accuracy, policy-flag
precision/recall, human-review rate, escalation rate, cost per item,
and measured latency. Time-saved uses the pack's stated manual
baseline (minutes per item for a human to sort by hand) and assumes
an auto-processed item still gets 0.5 minutes of human oversight,
while a review-queue item takes the full manual time.

Every number in the README and dashboard comes from the JSON this
script writes to eval/results.json. Nothing is hand-entered.
"""
from __future__ import annotations

import json
from pathlib import Path

from .engine import Engine, load_items, summarize
from .packs import PACK_NAMES, load_pack

ROOT = Path(__file__).resolve().parent.parent
OVERSIGHT_MINUTES_PER_AUTO_ITEM = 0.5


def _flag_metrics(processed, items):
    tp = fp = fn = 0
    for proc, item in zip(processed, items):
        predicted = set(proc["policy_flags"])
        truth = set(item["ground_truth"]["policy_flags"])
        tp += len(predicted & truth)
        fp += len(predicted - truth)
        fn += len(truth - predicted)
    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    return {"precision": round(precision, 4), "recall": round(recall, 4), "tp": tp, "fp": fp, "fn": fn}


def _run(items, pack, mode):
    engine = Engine()
    processed = engine.process_batch(items, pack, mode=mode)
    total = len(items)
    cat_acc = sum(1 for p, it in zip(processed, items) if p["category"] == it["ground_truth"]["category"]) / total
    pri_acc = sum(1 for p, it in zip(processed, items) if p["priority"] == it["ground_truth"]["priority"]) / total
    summary = summarize(processed)
    return processed, {
        "items": total,
        "classification_accuracy": round(cat_acc, 4),
        "priority_accuracy": round(pri_acc, 4),
        "policy_flags": _flag_metrics(processed, items),
        "review_rate": summary["review_rate"],
        "review_items": summary["review"],
        "escalated_items": summary["escalated"],
        "escalation_rate": round(summary["escalated"] / total, 4) if total else 0.0,
        "total_cost_usd": summary["total_cost"],
        "cost_per_item_usd": round(summary["total_cost"] / total, 6) if total else 0.0,
        "avg_latency_ms": summary["avg_latency_ms"],
    }


def evaluate_pack(name, data_dir=None):
    pack = load_pack(name)
    base = Path(data_dir) if data_dir else ROOT / "data"
    items = load_items(base / name / "items.jsonl")
    _, router_metrics = _run(items, pack, mode="router")
    _, single_metrics = _run(items, pack, mode="single")
    manual = pack["manual_minutes_per_item"]
    auto_items = router_metrics["items"] - router_metrics["review_items"]
    minutes_with_anyqueue = auto_items * OVERSIGHT_MINUTES_PER_AUTO_ITEM + router_metrics["review_items"] * manual
    minutes_manual = router_metrics["items"] * manual
    time_saved = {
        "manual_baseline_minutes_per_item": manual,
        "oversight_minutes_per_auto_item": OVERSIGHT_MINUTES_PER_AUTO_ITEM,
        "manual_total_minutes": minutes_manual,
        "with_anyqueue_minutes": round(minutes_with_anyqueue, 1),
        "minutes_saved": round(minutes_manual - minutes_with_anyqueue, 1),
        "hours_saved": round((minutes_manual - minutes_with_anyqueue) / 60, 2),
    }
    return {
        "pack": name,
        "display_name": pack["display_name"],
        "router": router_metrics,
        "single_tier": single_metrics,
        "time_saved": time_saved,
    }


def evaluate_all(data_dir=None):
    packs = [evaluate_pack(name, data_dir) for name in PACK_NAMES]

    def aggregate(key):
        items = sum(p["router"]["items"] for p in packs)
        return {
            "items": items,
            "classification_accuracy": round(sum(p["router"]["classification_accuracy"] * p["router"]["items"] for p in packs) / items, 4),
            "priority_accuracy": round(sum(p["router"]["priority_accuracy"] * p["router"]["items"] for p in packs) / items, 4),
            "review_rate": round(sum(p["router"]["review_items"] for p in packs) / items, 4),
            "cost_per_item_usd": round(sum(p["router"]["total_cost_usd"] for p in packs) / items, 6),
            "avg_latency_ms": round(sum(p["router"]["avg_latency_ms"] * p["router"]["items"] for p in packs) / items, 4),
        }

    single_items = sum(p["single_tier"]["items"] for p in packs)
    overall = {
        "router": aggregate("router"),
        "single_tier": {
            "classification_accuracy": round(sum(p["single_tier"]["classification_accuracy"] * p["single_tier"]["items"] for p in packs) / single_items, 4),
            "priority_accuracy": round(sum(p["single_tier"]["priority_accuracy"] * p["single_tier"]["items"] for p in packs) / single_items, 4),
            "cost_per_item_usd": round(sum(p["single_tier"]["total_cost_usd"] for p in packs) / single_items, 6),
            "avg_latency_ms": round(sum(p["single_tier"]["avg_latency_ms"] * p["single_tier"]["items"] for p in packs) / single_items, 4),
        },
        "hours_saved_total": round(sum(p["time_saved"]["hours_saved"] for p in packs), 2),
    }
    return {"packs": packs, "overall": overall, "assumptions": {
        "cost_model_usd_per_item": {"cheap_tier": 0.0002, "strong_tier": 0.0020},
        "oversight_minutes_per_auto_item": OVERSIGHT_MINUTES_PER_AUTO_ITEM,
        "manual_baseline_minutes_per_item_by_pack": {p["pack"]: p["time_saved"]["manual_baseline_minutes_per_item"] for p in packs},
    }}


def main():
    results = evaluate_all()
    out = ROOT / "eval" / "results.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    for pack in results["packs"]:
        r, s = pack["router"], pack["single_tier"]
        print(f"{pack['pack']}: router acc {r['classification_accuracy']:.2%} vs single {s['classification_accuracy']:.2%} | "
              f"priority {r['priority_accuracy']:.2%} | flags P{r['policy_flags']['precision']:.2f}/R{r['policy_flags']['recall']:.2f} | "
              f"review {r['review_rate']:.2%} | ${r['cost_per_item_usd']:.6f}/item | saved {pack['time_saved']['hours_saved']}h")
    o = results["overall"]
    print(f"OVERALL router acc {o['router']['classification_accuracy']:.2%} vs single {o['single_tier']['classification_accuracy']:.2%} | hours saved {o['hours_saved_total']}")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
