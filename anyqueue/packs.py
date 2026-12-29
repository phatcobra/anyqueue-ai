"""Domain pack loading.

A pack is a single JSON file: categories (with keyword sets, owner and
next-action template), priority signals, field extractors, structured
field rules, and policy rules. The engine contains zero pack-specific
code. Register new CLI and evaluation packs separately (see README).
"""
from __future__ import annotations

import json
from pathlib import Path

PACKS_DIR = Path(__file__).resolve().parent.parent / "packs"
PACK_NAMES = ["support", "applications", "invoices"]


def load_pack(name, packs_dir=None):
    base = Path(packs_dir) if packs_dir else PACKS_DIR
    path = base / name / "pack.json"
    with open(path, encoding="utf-8") as fh:
        pack = json.load(fh)
    pack["_name"] = name
    return pack


def load_all_packs(packs_dir=None):
    return [load_pack(name, packs_dir) for name in PACK_NAMES]
