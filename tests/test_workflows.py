"""End-to-end checks on generated data and isolated local entry points."""

import io
import json
from pathlib import Path

import pytest

from anyqueue import cli, dashboard, evaluate, generate
from anyqueue.engine import load_items
from proof import check_deployment

ROOT = Path(__file__).resolve().parents[1]


def test_example_review_and_privacy_boundary(tmp_path, monkeypatch):
    sample = tmp_path / "sample.jsonl"
    items = [
        {"id": "S-1", "text": "Refund this payment", "fields": {"refund_amount": 100}},
        {"id": "S-2", "text": "Refund this payment", "fields": {"refund_amount": 101}},
    ]
    sample.write_text("".join(json.dumps(row) + "\n" for row in items), encoding="utf-8")
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    assert cli.main(["--pack", "support", "--data", str(sample)]) == 0
    audit = json.loads((tmp_path / "output" / "audit-support.json").read_text(encoding="utf-8"))
    assert [a["decision"] for a in audit] == ["auto", "review"]
    assert audit[1]["policy_flags"] == ["supervisor-refund-review"]
    assert audit[1]["evidence"]["review_reasons"] == ["policy-flagged"]
    assert "text" not in audit[1]


def test_generated_inputs_and_report_reproduce(tmp_path, monkeypatch):
    monkeypatch.setattr(generate, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(evaluate, "ROOT", tmp_path)
    monkeypatch.setattr(dashboard, "ROOT", tmp_path)
    generate.main()
    for name in generate.GENERATORS:
        base = tmp_path / "data" / name
        rows = load_items(base / "items.jsonl")
        assert rows == load_items(ROOT / "data" / name / "items.jsonl")
        assert [x["fields"] for x in rows] == [x["fields"] for x in load_items(base / "items.csv")]
    evaluate.main()
    path = dashboard.build_dashboard()
    assert path == tmp_path / "dashboard" / "index.html"
    assert path.read_text(encoding="utf-8") == (ROOT / "dashboard" / "index.html").read_text(encoding="utf-8")


def test_dashboard_escapes_labels_and_uses_summary_counts(tmp_path):
    results = json.loads((ROOT / "eval" / "results.json").read_text(encoding="utf-8"))
    results["packs"][0]["display_name"] = "<b>Example</b>"
    results["packs"][0]["router"]["review_items"] += 1
    n_review = sum(p["router"]["review_items"] for p in results["packs"])
    report = tmp_path / "example.json"
    report.write_text(json.dumps(results), encoding="utf-8")
    page = dashboard.build_dashboard(report, tmp_path / "index.html").read_text(encoding="utf-8")
    assert "&lt;b&gt;Example&lt;/b&gt;" in page
    assert "<b>Example</b>" not in page
    assert f"{n_review:,} / {results['overall']['router']['items']:,}" in page
    assert "Synthetic data" in page


@pytest.fixture
def block_network(monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("unexpected outbound request")

    monkeypatch.setattr(check_deployment.urllib.request, "urlopen", fail)


def test_default_proof_ignores_ambient_cloud_settings(monkeypatch, block_network, capsys):
    monkeypatch.setenv("ANYQUEUE_FUNCTION_URL", "https://example.invalid/dummy")
    monkeypatch.setenv("AUDIT_TABLE", "fake-test-table")
    assert check_deployment.main([]) == 0
    assert check_deployment.os.getenv("AUDIT_TABLE") == "fake-test-table"
    out = capsys.readouterr().out
    assert "LOCAL PROOF: PASS" in out
    assert "dummy" not in out


@pytest.mark.parametrize("url", ["", "http://example.invalid/dummy"])
def test_live_proof_requires_https(url, monkeypatch, block_network):
    monkeypatch.setenv("ANYQUEUE_FUNCTION_URL", url)
    assert check_deployment.main(["--live"]) == 2


@pytest.mark.parametrize("ok", [True, False])
def test_live_proof_redacts_urls(monkeypatch, capsys, ok):
    monkeypatch.setenv("ANYQUEUE_FUNCTION_URL", "https://example.invalid/dummy")

    def simulated_response(request, timeout):
        if not ok:
            raise OSError(request.full_url)
        payload = json.loads(request.data)
        from lambda_handler import handler

        return io.BytesIO(json.dumps(handler(payload)).encode())

    monkeypatch.delenv("AUDIT_TABLE", raising=False)
    monkeypatch.setattr(check_deployment.urllib.request, "urlopen", simulated_response)
    assert check_deployment.main(["--live"]) == (0 if ok else 1)
    assert "dummy" not in capsys.readouterr().out
