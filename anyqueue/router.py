"""Two-tier rules router. Both tiers are fixed keyword rules, not AI models.

Strategy: try the cheap tier first. Escalate to the strong tier when
the cheap answer is not trustworthy — low confidence, or no keyword
evidence at all. Every routing decision is returned with the tiers
used, the total cost, and the summed measured latency, so the audit
log can show exactly what each item cost and why.

``mode="single"`` disables routing (cheap tier only) and exists so the
eval harness can compare router vs. single-tier on identical data.
"""
from __future__ import annotations

from .backends import CheapBackend, StrongBackend

ESCALATE_BELOW_CONFIDENCE = 0.65


class ModelRouter:
    def __init__(self, cheap=None, strong=None):
        self.cheap = cheap or CheapBackend()
        self.strong = strong or StrongBackend()

    def classify(self, item, pack, mode="router"):
        first = self.cheap.classify(item, pack)
        if mode == "single":
            return {**first, "tiers_used": ["cheap"], "escalated": False}
        if first["confidence"] >= ESCALATE_BELOW_CONFIDENCE:
            return {**first, "tiers_used": ["cheap"], "escalated": False}
        second = self.strong.classify(item, pack)
        return {
            **second,
            "tiers_used": ["cheap", "strong"],
            "escalated": True,
            "cost": round(first["cost"] + second["cost"], 6),
            "latency_ms": round(first["latency_ms"] + second["latency_ms"], 4),
        }
