from anyqueue.engine import Engine
from anyqueue.generate import GENERATORS, generate_pack
from anyqueue.packs import PACK_NAMES, load_all_packs, load_pack


def test_all_packs_load_and_have_required_shape():
    packs = load_all_packs()
    assert [p["_name"] for p in packs] == PACK_NAMES
    for pack in packs:
        assert pack["manual_minutes_per_item"] > 0
        assert len(pack["categories"]) >= 3
        for spec in pack["categories"].values():
            assert spec["keywords"], "every category needs cheap-tier keywords"
            assert spec["owner"]
            assert spec["next_action"]


def test_datasets_have_gold_labels_and_expected_size():
    for name in PACK_NAMES:
        items = generate_pack(name)
        assert len(items) == 1000
        pack = load_pack(name)
        for item in items:
            truth = item["ground_truth"]
            assert truth["category"] in pack["categories"]
            assert truth["priority"] in ("high", "medium", "low")
            assert isinstance(truth["policy_flags"], list)


def test_applications_pack_has_no_protected_trait_fields():
    """Applications data may only carry stated-requirement fields."""
    allowed = {"years_experience", "has_required_skill", "missing_resume", "missing_contact"}
    for item in generate_pack("applications", n=200):
        assert set(item["fields"].keys()) == allowed
    import re

    pack_text = str(load_pack("applications")).lower()
    for banned in ["race", "gender", "religion", "age", "disability", "nationality", "pregnancy", "ethnicity", "marital"]:
        assert not re.search(rf"\b{banned}\b", pack_text), f"pack must not reference {banned}"


def test_pack_accuracy_is_strong_on_gold_data():
    """Router mode should classify the large majority of gold items correctly."""
    for name in PACK_NAMES:
        pack = load_pack(name)
        items = generate_pack(name, n=300)
        processed = Engine().process_batch(items, pack)
        correct = sum(1 for p, it in zip(processed, items) if p["category"] == it["ground_truth"]["category"])
        assert correct / len(items) >= 0.85, f"{name}: {correct}/{len(items)}"


def test_generator_registry_covers_all_packs():
    assert set(GENERATORS) == set(PACK_NAMES)
