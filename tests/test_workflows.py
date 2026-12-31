"""End-to-end checks on generated data and isolated local entry points."""

import json
from pathlib import Path
from unittest.mock import MagicMock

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
        for filename in ("items.csv", "items.jsonl"):
            generated = (base / filename).read_text(encoding="utf-8")
            assert generated == (ROOT / "data" / name / filename).read_text(encoding="utf-8")
    evaluate.main()
    path = dashboard.build_dashboard()
    assert path == tmp_path / "dashboard" / "index.html"
    page = path.read_text(encoding="utf-8")
    assert page == (ROOT / "dashboard" / "index.html").read_text(encoding="utf-8")
    policy = (
        '<meta http-equiv="Content-Security-Policy" content="'
        "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
        '">'
    )
    assert page.split('<meta charset="utf-8">', 1)[1].lstrip().startswith(policy)
    assert "<script" not in page.lower()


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

    monkeypatch.setattr(check_deployment, "HTTPSConnection", fail)


def test_default_proof_ignores_ambient_cloud_settings(monkeypatch, block_network, capsys):
    monkeypatch.setenv("ANYQUEUE_FUNCTION_URL", "https://example.invalid/dummy")
    monkeypatch.setenv("ANYQUEUE_TRUSTED_HOST", "example.invalid")
    monkeypatch.setenv("AUDIT_TABLE", "fake-test-table")
    assert check_deployment.main([]) == 0
    assert check_deployment.os.getenv("AUDIT_TABLE") == "fake-test-table"
    out = capsys.readouterr().out
    assert "LOCAL PROOF: PASS" in out
    assert "dummy" not in out


@pytest.mark.parametrize(
    "url",
    [
        "",
        "http://example.invalid",
        "file:///sample",
        "https://unapproved.invalid",
        "https://example.invalid.suffix.invalid",
        "https://name@example.invalid",
        "https://example.invalid:444",
        "https://example.invalid/?query",
        "https://example.invalid/#frag",
        "https://example.invalid//other",
        "https://example.invalid/../other",
        "https://example.invalid/%2e",
        "https://example.invalid/line\nbreak",
        " https://example.invalid",
        "https://example.invalid/path space",
    ],
)
def test_untrusted_urls_blocked_before_connect(url, monkeypatch, block_network):
    monkeypatch.setenv("ANYQUEUE_FUNCTION_URL", url)
    monkeypatch.setenv("ANYQUEUE_TRUSTED_HOST", "example.invalid")
    assert check_deployment.main(["--live"]) == 2


@pytest.mark.parametrize("host", ["", "localhost", "127.0.0.1", "*.invalid", "name@example.invalid"])
def test_live_proof_requires_trusted_dns_name(host, monkeypatch, block_network):
    monkeypatch.setenv("ANYQUEUE_FUNCTION_URL", f"https://{host}/sample")
    monkeypatch.setenv("ANYQUEUE_TRUSTED_HOST", host)
    assert check_deployment.main(["--live"]) == 2


@pytest.fixture
def endpoint(monkeypatch):
    monkeypatch.setenv("ANYQUEUE_FUNCTION_URL", "https://example.invalid:443/sample")
    monkeypatch.setenv("ANYQUEUE_TRUSTED_HOST", "example.invalid")
    monkeypatch.delenv("AUDIT_TABLE", raising=False)
    connect = MagicMock()
    monkeypatch.setattr(check_deployment, "HTTPSConnection", connect)
    response = connect.return_value.getresponse.return_value.__enter__.return_value
    response.status = 200
    return connect, response


def test_live_proof_one_exact_post(endpoint, capsys):
    from lambda_handler import handler

    connect, response = endpoint
    response.read.return_value = json.dumps(handler(check_deployment.SAMPLE)).encode()
    assert check_deployment.main(["--live"]) == 0
    connect.assert_called_once_with("example.invalid", port=443, timeout=30)
    connect.return_value.request.assert_called_once_with(
        "POST",
        "/sample",
        body=json.dumps(check_deployment.SAMPLE).encode(),
        headers={"Content-Type": "application/json"},
    )
    response.read.assert_called_once_with(check_deployment.MAX_RESPONSE_BYTES + 1)
    connect.return_value.close.assert_called_once()
    assert "example.invalid" not in capsys.readouterr().out


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308, 500])
def test_redirects_and_errors_never_repost(status, endpoint, capsys):
    connect, response = endpoint
    response.status = status
    response.headers = {"Location": "https://other.invalid/dummy"}
    assert check_deployment.main(["--live"]) == 1
    connect.assert_called_once()
    connect.return_value.request.assert_called_once()
    connect.return_value.close.assert_called_once()
    response.read.assert_not_called()
    assert ".invalid" not in capsys.readouterr().out


@pytest.mark.parametrize("body", [b"not json", b"{}", b" " * 65537, OSError("example.invalid")])
def test_live_proof_bad_responses_fail_closed(endpoint, capsys, body):
    connect, response = endpoint
    if isinstance(body, Exception):
        response.read.side_effect = body
    else:
        response.read.return_value = body
    assert check_deployment.main(["--live"]) == 1
    connect.return_value.close.assert_called_once()
    assert "example.invalid" not in capsys.readouterr().out


@pytest.mark.parametrize("name", list(generate.GENERATORS))
def test_scenario_cycles_have_fresh_ids_and_local_references(name):
    first = generate.generate_pack(name)
    repeated = generate.generate_pack(name, n=2 * len(first))
    assert repeated[: len(first)] == first
    assert len({item["id"] for item in repeated}) == len(repeated)
    if name == "invoices":
        assert {i["dedup_key"] for i in first}.isdisjoint({i["dedup_key"] for i in repeated[len(first) :]})
        seen = set()
        for invoice in repeated:
            assert invoice["fields"]["is_duplicate"] == (invoice["dedup_key"] in seen)
            seen.add(invoice["dedup_key"])
