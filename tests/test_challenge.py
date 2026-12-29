"""Check that the out-of-template report remains separate and reproducible."""

import json
from collections import Counter

import pytest

from anyqueue import challenge
from anyqueue.engine import load_items
from anyqueue.packs import PACK_NAMES


def test_published_development_report_is_reproducible(tmp_path, monkeypatch):
    report = challenge.ROOT / "eval" / "challenge-results.json"
    cases = challenge.load_cases()
    assert Counter(case["pack"] for case in cases) == dict.fromkeys(PACK_NAMES, 6)
    # Only redirect the report output. Keep fixture overlap checks on the project files.
    monkeypatch.setattr(challenge, "REPORT", tmp_path / report.name)
    challenge.main()
    assert challenge.REPORT.read_text(encoding="utf-8") == report.read_text(encoding="utf-8")
    results = json.loads(report.read_text(encoding="utf-8"))
    for mode in ("single", "router"):
        summary = results[mode]
        rows = summary["cases"]
        assert len(cases) == summary["items"] == len(rows)
        assert [row["id"] for row in rows] == [c["item"]["id"] for c in cases]
        assert sum(row["expected"] == row["actual"] for row in rows) == summary["category_correct"]
        assert summary["exact_policy_matches"] == len(cases)
        assert all(row["decision"] == "review" for row in rows if row["expected_flags"])


def test_category_errors_separate_auto_from_review():
    challenge_cases = challenge.load_cases()
    result = challenge.score(challenge_cases, "router")
    auto_ids = set(result["category_errors_auto"])
    review_ids = set(result["category_errors_review"])
    assert auto_ids.isdisjoint(review_ids)
    for case in result["cases"]:
        missed = case["expected"] != case["actual"]
        assert (case["id"] in auto_ids) == (missed and case["decision"] == "auto")
        assert (case["id"] in review_ids) == (missed and case["decision"] == "review")


def test_label_change_does_not_change_routing():
    case = challenge.load_cases()[0]
    original = challenge.score([case], "router")
    case["expected"]["category"] = "technical"
    changed = challenge.score([case], "router")
    assert changed["cases"][0]["actual"] == original["cases"][0]["actual"]
    assert changed["category_correct"] != original["category_correct"]


@pytest.mark.parametrize("failure", ["copy", "fixture", "label"])
def test_challenge_rejects_overlap_and_leaked_labels(tmp_path, failure):
    cases = challenge.load_cases()
    if failure == "fixture":
        fixture = load_items(challenge.ROOT / "data" / "support" / "items.jsonl")[0]
        cases[0]["item"]["text"] = fixture["text"].upper() + "!"
    elif failure == "copy":
        cases[0]["item"]["text"] = cases[1]["item"]["text"]
    else:
        cases[0]["item"]["ground_truth"] = cases[0]["expected"]
    path = tmp_path / "invalid.jsonl"
    path.write_text("".join(json.dumps(c) + "\n" for c in cases), encoding="utf-8")
    with pytest.raises(ValueError):
        challenge.load_cases(path)
