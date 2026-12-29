# AnyQueue AI

[![CI](https://github.com/phatcobra/anyqueue-ai/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/phatcobra/anyqueue-ai/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-286292)](pyproject.toml)
[![Live demo](https://img.shields.io/badge/Live_demo-routing_report-067763)](https://phatcobra.github.io/anyqueue-ai/)

**Which items can a team route automatically, and which need a person?** AnyQueue applies the same Python engine to support tickets, job applications and invoices. A JSON file supplies the vocabulary, policy rules and next steps for each queue. Both classification passes use **fixed rules**. The demo runs offline without a model, API key or cloud account.

[Open the live demo](https://phatcobra.github.io/anyqueue-ai/) · [Inspect the metrics](eval/results.json) · [Trace a policy](packs/support/pack.json)

![AnyQueue dashboard showing the review queue and accuracy on synthetic data](docs/dashboard-preview.png)

## Quick start

Use Python 3.11 or later. CI uses the version in [`.python-version`](.python-version). The demo needs only the standard library. From a checkout, run the commands below in the project root.

```sh
python -m anyqueue.cli --pack support
python -m anyqueue.cli --pack invoices --mode single
python -m anyqueue.cli --pack applications
```

Each run prints a summary and up to three review examples. Inspect `output/audit-support.json` for the rule tiers, policy flags and review reasons for each ticket. Another run of the same pack replaces that audit file. The CLI produces drafts and routing decisions. It never sends replies, transfers funds or makes hiring decisions.

### Try a policy boundary

Save these two fictional items as `sample.jsonl`, one per line.

```jsonl
{"id":"S-1","text":"Refund this payment","fields":{"refund_amount":100}}
{"id":"S-2","text":"Refund this payment","fields":{"refund_amount":101}}
```

```sh
python -m anyqueue.cli --pack support --data sample.jsonl
```

Both route to billing. Only `S-2` receives the `supervisor-refund-review` flag, because the policy applies **above** 100. The summary should show one automatic decision and one review. The [workflow tests](tests/test_workflows.py) check this example.

The CLI accepts JSONL or CSV. Supply `id`, `text` and a `fields` object encoded as JSON. Invoices can include a `dedup_key` for duplicate detection within a batch. See [sample CSV](data/invoices/items.csv). Use invented records. Logs can include identifiers and extracted fields such as email addresses. Keep private data outside the checkout.

## How routing works

1. The [first pass](anyqueue/backends.py) scores keywords and assigns priority. A score below 0.65 triggers the [router](anyqueue/router.py) to consult a wider vocabulary and structured field rules. The `single` option skips that second pass.
2. The [engine](anyqueue/engine.py) extracts fields, checks each policy and drafts a next action for the chosen owner. Any policy flag or final confidence below 0.65 sends the item to review. Escalating to a second pass and requesting human review are separate decisions.
3. The [evaluator](anyqueue/evaluate.py) compares both modes on identical records. The engine removes `ground_truth` before classification. The evaluator uses it for scoring.

To change a queue, edit a [pack](packs/) and rerun its tests. Confidence thresholds currently live in the router and engine. A new domain also needs registration in [packs.py](anyqueue/packs.py) and the [CLI](anyqueue/cli.py), plus labeled examples and a [generator](anyqueue/generate.py) for the full evaluation.

## Results and limitations

On **3,000 synthetic records**, the second pass raised category accuracy from **86.47% to 100%**. The router still sent **908 items** for human review. A correct category alone does not clear a policy check.

| Queue | Items | First pass accuracy | Router accuracy | Human review |
| --- | ---: | ---: | ---: | ---: |
| Support | 1,000 | 89.9% | 100% | 161 |
| Applications | 1,000 | 81.2% | 100% | 209 |
| Invoices | 1,000 | 88.3% | 100% | 538 |

The generator shares terms and assumptions with the rules. These scores include reviewed items and measure fixture behavior. Real-world accuracy, fairness and safe automation rates remain untested. Confidence is a rule score with no probability calibration. The optional `LLMBackend` is an unimplemented interface.

The report estimates time and cost from stated per-item prices and handling times in [the results file](eval/results.json). There were no paid calls or measured staff savings. Local latency varies between runs.

### Reproduce the report

The [live demo](https://phatcobra.github.io/anyqueue-ai/) displays aggregate results and accepts no uploads. For a local rebuild in a disposable checkout, run these commands. They replace the generated fixtures, evaluation JSON and dashboard respectively.

```sh
python -m anyqueue.generate
python -m anyqueue.evaluate
python -m anyqueue.dashboard
```

Open [`dashboard/index.html`](dashboard/index.html) in a browser. The HTML works offline. The CLI's `--data` argument only changes that run's audit. The report always uses the labeled datasets under `data/`.

## Development and testing

Use [uv](https://docs.astral.sh/uv/) to reproduce the development tools locked in [`uv.lock`](uv.lock). The first sync downloads the tools. Tests and local proof run offline.

```sh
uv sync --locked --extra dev --no-install-project
uv run --no-sync ruff check .
uv run --no-sync python -m mypy
uv run --no-sync python -m pytest -q --cov=anyqueue --cov-report=term-missing
uv run --no-sync python proof/check_deployment.py
```

[CI](.github/workflows/ci.yml) checks pushes to main and pull requests. It enforces 80% combined line and branch coverage on the engine package, rebuilds the aggregate report and checks it against the committed HTML. Successful main builds publish only that HTML to GitHub Pages.

## Optional AWS example

The [SAM template](infra/template.yaml) describes a scheduled Lambda, DynamoDB audit storage and CloudWatch monitoring. The default proof invokes the handler locally with a synthetic batch and disables external writes. A passing local check establishes only local behavior.

The template provisions no HTTP endpoint. The separate `--live` mode requires an operator-provided HTTPS endpoint that accepts the sample event, plus `ANYQUEUE_FUNCTION_URL` in the process environment. See [environment settings](.env.example). Deployment and authorization are outside the local demo. Keep credentials and endpoints private.

## Project information

Read the [contribution guide](CONTRIBUTING.md), [code of conduct](CODE_OF_CONDUCT.md), [security policy](SECURITY.md) and [rights notice](LICENSE). This public portfolio project reserves all rights.
