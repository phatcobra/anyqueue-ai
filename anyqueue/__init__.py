"""AnyQueue — one rules engine, any inbox. Fixed rules; no AI model is called.

A domain-agnostic intake engine: classify, prioritise, check policy,
route between rule tiers, draft the next action, and send anything
uncertain or flagged to a human review queue — with a full audit log.
Domain behaviour lives entirely in packs (packs/<name>/pack.json).
"""

__version__ = "0.1.0"
