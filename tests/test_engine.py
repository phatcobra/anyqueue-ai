import json

from anyqueue.engine import Engine, load_items
from anyqueue.generate import generate_pack
from anyqueue.packs import load_pack


def test_engine_processes_all_packs_with_same_code():
    """The universality claim: one Engine class, three packs, no pack-specific code."""
    engine = Engine()
    for name in ["support", "applications", "invoices"]:
        pack = load_pack(name)
        items = generate_pack(name, n=60)
        processed = engine.process_batch(items, pack)
        assert len(processed) == 60
        for result in processed:
            assert result["category"] in pack["categories"]
            assert result["decision"] in ("auto", "review")
            assert result["next_action_draft"]
            assert result["owner"]


def test_flagged_items_never_auto_close():
    pack = load_pack("support")
    engine = Engine()
    item = {
        "id": "T-1",
        "text": "My credit card was charged wrong and my attorney mentioned a chargeback.",
        "fields": {"refund_amount": 300},
    }
    (result,) = engine.process_batch([item], pack)
    assert "legal-review" in result["policy_flags"]
    assert result["decision"] == "review"


def test_low_confidence_items_go_to_review():
    pack = load_pack("support")
    engine = Engine()
    item = {"id": "T-2", "text": "Hello, I have a question about something.", "fields": {}}
    (result,) = engine.process_batch([item], pack)
    assert result["decision"] == "review"
    assert "low-confidence" in result["review_reasons"]


def test_audit_log_records_evidence():
    pack = load_pack("invoices")
    engine = Engine()
    items = generate_pack("invoices", n=10)
    engine.process_batch(items, pack)
    assert len(engine.audit_log) == 10
    for entry in engine.audit_log:
        assert entry["tiers_used"]
        assert "confidence" in entry
        assert "evidence" in entry


def test_engine_ignores_ground_truth():
    """Ground truth is for scoring only; removing it must not change output."""
    pack = load_pack("support")
    items = generate_pack("support", n=20)
    with_truth = Engine().process_batch(items, pack)
    stripped = [{k: v for k, v in it.items() if k != "ground_truth"} for it in items]
    without_truth = Engine().process_batch(stripped, pack)
    assert [p["category"] for p in with_truth] == [p["category"] for p in without_truth]


def test_load_items_csv_round_trip(tmp_path):
    pack_items = generate_pack("support", n=5)
    path = tmp_path / "items.csv"
    import csv as csv_mod

    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv_mod.DictWriter(fh, fieldnames=["id", "text", "fields", "dedup_key", "ground_truth"])
        writer.writeheader()
        for item in pack_items:
            writer.writerow({
                "id": item["id"], "text": item["text"],
                "fields": json.dumps(item["fields"]), "dedup_key": "",
                "ground_truth": json.dumps(item["ground_truth"]),
            })
    loaded = load_items(path)
    assert [i["id"] for i in loaded] == [i["id"] for i in pack_items]
    assert loaded[0]["fields"] == pack_items[0]["fields"]
