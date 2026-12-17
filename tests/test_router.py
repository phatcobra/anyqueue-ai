from anyqueue.backends import CHEAP_COST_PER_ITEM, STRONG_COST_PER_ITEM, CheapBackend, StrongBackend
from anyqueue.packs import load_pack
from anyqueue.router import ModelRouter


def test_router_keeps_clear_items_on_cheap_tier():
    pack = load_pack("support")
    item = {
        "id": "R-1",
        "text": "My credit card was charged the wrong amount. The invoice and payment price do not match, and billing should review it.",
        "fields": {},
    }
    result = ModelRouter().classify(item, pack)
    assert result["tiers_used"] == ["cheap"]
    assert result["escalated"] is False
    assert result["category"] == "billing"
    assert result["cost"] == CHEAP_COST_PER_ITEM


def test_router_escalates_ambiguous_items_to_strong_tier():
    pack = load_pack("support")
    item = {
        "id": "R-2",
        "text": "I get a blank screen with a spinning wheel, the page times out, and the sync never finishes.",
        "fields": {},
    }
    result = ModelRouter().classify(item, pack)
    assert result["escalated"] is True
    assert result["tiers_used"] == ["cheap", "strong"]
    assert result["category"] == "technical"
    assert result["cost"] == round(CHEAP_COST_PER_ITEM + STRONG_COST_PER_ITEM, 6)


def test_single_mode_never_escalates():
    pack = load_pack("support")
    item = {"id": "R-3", "text": "I get a blank screen with a spinning wheel.", "fields": {}}
    result = ModelRouter().classify(item, pack, mode="single")
    assert result["tiers_used"] == ["cheap"]
    assert result["escalated"] is False


def test_strong_backend_uses_field_rules():
    pack = load_pack("invoices")
    item = {
        "id": "R-4",
        "text": "Invoice INV-9001 from a vendor for $300. Please process.",
        "fields": {"amount": 300, "po_number": None, "is_duplicate": False},
    }
    result = StrongBackend().classify(item, pack)
    assert result["category"] == "missing-po"
    cheap = CheapBackend().classify(item, pack)
    assert cheap["confidence"] < result["confidence"]
