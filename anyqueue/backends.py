"""Classification backends.

Two deterministic local backends ship in the box and need NO API keys:

* ``CheapBackend``  — a fast keyword pass over a small keyword set.
  This is the "cheap/fast tier" of the rules router.
* ``StrongBackend`` — an expanded pass: the full synonym set, plus the
  pack's structured field rules (the "strong tier").

An optional LLM backend interface is defined at the bottom
(``LLMBackend``) so a real model can be dropped in behind the same
``classify(item, pack) -> dict`` contract; it is intentionally not
wired to any provider and raises if used without an injected client.

Cost model (illustrative, stated in the README): every backend call is
charged a flat per-item cost — cheap $0.0002, strong $0.0020 — roughly
the ratio between a small and a large hosted model. Latency is real,
measured with ``time.perf_counter`` around each call.
"""
from __future__ import annotations

import time

CHEAP_COST_PER_ITEM = 0.0002
STRONG_COST_PER_ITEM = 0.0020


def _score_categories(item, pack, keyword_key):
    text = (item.get("text") or "").lower()
    scores = {}
    for category, spec in pack["categories"].items():
        score = 0
        for term in spec.get(keyword_key, []):
            if term.lower() in text:
                score += 1
        scores[category] = score
    return scores


def _priority(item, pack, signal_key):
    """Priority from the pack's urgency signals visible to this tier."""
    text = (item.get("text") or "").lower()
    signals = pack.get("priority_signals", {})
    if signal_key == "strong":
        high_terms = signals.get("cheap_high", []) + signals.get("strong_high", [])
        medium_terms = signals.get("cheap_medium", []) + signals.get("strong_medium", [])
    else:
        high_terms = signals.get("cheap_high", [])
        medium_terms = signals.get("cheap_medium", [])
    for term in high_terms:
        if term.lower() in text:
            return "high"
    # Structured urgency: a pack may declare field thresholds for priority.
    fields = item.get("fields") or {}
    for rule in pack.get("priority_field_rules", []):
        value = fields.get(rule["field"])
        if value is not None and isinstance(value, (int, float)) and value > rule["gt"]:
            return rule.get("priority", "high")
    for term in medium_terms:
        if term.lower() in text:
            return "medium"
    return "low"


def _pick(scores):
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    top_cat, top_score = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0
    # Confidence: share of the top score over the top two, damped when
    # the absolute evidence is thin.
    if top_score == 0:
        return top_cat, 0.0, 0, 0
    confidence = top_score / (top_score + second + 1)
    return top_cat, round(confidence, 4), top_score, second


class CheapBackend:
    """Fast tier: small keyword set only, no field rules."""

    name = "cheap"
    cost_per_item = CHEAP_COST_PER_ITEM

    def classify(self, item, pack):
        start = time.perf_counter()
        scores = _score_categories(item, pack, "keywords")
        category, confidence, _, _ = _pick(scores)
        priority = _priority(item, pack, "cheap")
        latency_ms = (time.perf_counter() - start) * 1000.0
        return {
            "category": category,
            "confidence": confidence,
            "priority": priority,
            "tier": self.name,
            "cost": self.cost_per_item,
            "latency_ms": round(latency_ms, 4),
        }


class StrongBackend:
    """Strong tier: full synonym set plus structured field rules."""

    name = "strong"
    cost_per_item = STRONG_COST_PER_ITEM

    def classify(self, item, pack):
        start = time.perf_counter()
        scores = _score_categories(item, pack, "keywords")
        strong_scores = _score_categories(item, pack, "strong_keywords")
        for cat, extra in strong_scores.items():
            scores[cat] = scores.get(cat, 0) + extra
        # Structured field rules: deterministic checks over item fields.
        fields = item.get("fields") or {}
        for rule in pack.get("field_rules", []):
            if _field_rule_matches(fields, rule):
                scores[rule["category"]] = scores.get(rule["category"], 0) + rule.get("bonus", 3)
        category, confidence, _, _ = _pick(scores)
        priority = _priority(item, pack, "strong")
        latency_ms = (time.perf_counter() - start) * 1000.0
        return {
            "category": category,
            "confidence": confidence,
            "priority": priority,
            "tier": self.name,
            "cost": self.cost_per_item,
            "latency_ms": round(latency_ms, 4),
        }


def _field_rule_matches(fields, rule):
    value = fields.get(rule["field"])
    op = rule["op"]
    if op == "missing":
        return value is None or value == "" or value is False and rule.get("missing_means_false")
    if op == "is_true":
        return value is True
    if op == "is_false":
        return value is False
    if op == "lt":
        return isinstance(value, (int, float)) and value < rule["value"]
    if op == "gte":
        return isinstance(value, (int, float)) and value >= rule["value"]
    if op == "gt":
        return isinstance(value, (int, float)) and value > rule["value"]
    if op == "not_none":
        return value is not None
    raise ValueError(f"unknown field rule op: {op}")


class LLMBackend:
    """Optional LLM backend interface (not configured by default).

    Inject any callable ``client(prompt: str) -> str`` that returns the
    category name. This exists to document the integration point; the
    shipped engine runs fully offline on the deterministic backends.
    """

    name = "llm"
    cost_per_item = STRONG_COST_PER_ITEM

    def __init__(self, client=None):
        self.client = client

    def classify(self, item, pack):  # pragma: no cover - integration stub
        if self.client is None:
            raise RuntimeError(
                "LLMBackend has no client configured. The shipped engine "
                "uses the deterministic local backends; inject a client "
                "callable to use a real model."
            )
        raise NotImplementedError("Wire client output parsing for your provider.")
