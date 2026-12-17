from anyqueue.evaluate import evaluate_all, evaluate_pack
from anyqueue.generate import generate_pack


def test_eval_reproducible():
    first = evaluate_pack("support")
    second = evaluate_pack("support")
    # Latency is measured, so it may differ; everything else must be identical.
    for metrics in (first, second):
        metrics["router"].pop("avg_latency_ms")
        metrics["single_tier"].pop("avg_latency_ms")
    assert first == second


def test_eval_reports_all_packs_and_router_beats_single_on_accuracy():
    results = evaluate_all()
    assert [p["pack"] for p in results["packs"]] == ["support", "applications", "invoices"]
    overall = results["overall"]
    assert overall["router"]["items"] == 3000
    assert overall["router"]["classification_accuracy"] >= overall["single_tier"]["classification_accuracy"]
    assert overall["hours_saved_total"] > 0
    assert results["assumptions"]["manual_baseline_minutes_per_item_by_pack"]


def test_generation_is_deterministic():
    assert generate_pack("invoices", n=50) == generate_pack("invoices", n=50)
    assert generate_pack("applications", n=50) == generate_pack("applications", n=50)
    assert generate_pack("support", n=50) == generate_pack("support", n=50)
