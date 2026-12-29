# AnyQueue AI

[![CI](https://github.com/phatcobra/anyqueue-ai/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/phatcobra/anyqueue-ai/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-286292)](pyproject.toml)
[![Live demo](https://img.shields.io/badge/Live_demo-routing_report-067763)](https://phatcobra.github.io/anyqueue-ai/)

**908 of 3,000 synthetic items went to human review.** AnyQueue uses two passes of fixed Python rules to sort support tickets, job applications and invoices. A policy flag sends an item to a person even when the category looks certain.

The router matched every category on the generated fixtures. On [18 handwritten examples](examples/unfamiliar.jsonl), it matched **12 of 18** and routed **two mistakes automatically**. [See which cases failed](#unfamiliar-wording-and-conflicting-evidence).

[Open the live demo](https://phatcobra.github.io/anyqueue-ai/) · [Inspect the metrics](eval/results.json) · [Trace a policy](packs/support/pack.json)

Try both paths from the project root with Python 3.11 or later. No package installation, model, API key or cloud account is needed.

```sh
python -m anyqueue.cli --pack support
python -m anyqueue.challenge
```

The first command routes 1,000 fictional tickets and writes `output/audit-support.json`. The second prints the misses for both modes and rebuilds [the separate case report](eval/challenge-results.json).

![AnyQueue dashboard showing the review queue and accuracy on synthetic data](docs/dashboard-preview.png)

## Quick start

CI uses the version in [`.python-version`](.python-version). To try another queue or disable the second pass, run either command below.

```sh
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

The CLI accepts JSONL or CSV. Supply `id`, `text` and a `fields` object encoded as JSON. Invoices can include a `dedup_key` for duplicate detection within a batch. See [sample CSV](data/invoices/items.csv). Use invented records. Logs can include identifiers and extracted fields such as email addresses. Keep private data outside the checkout. The [ignore rules](.gitignore) help keep new data dumps out of Git, but they cannot protect edits to tracked files.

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

### Unfamiliar wording and conflicting evidence

The [challenge](anyqueue/challenge.py) runs the same six handwritten examples per queue through both modes. It keeps labels separate from inputs and rejects text that matches another case or a generated record after removing punctuation, spaces and case distinctions. Both modes process the same order, so the duplicate invoice arrives after its original.

| Mode | Correct category | Correct policy flags | Sent to review | Wrong category, sent to review | Wrong category, automatic |
| --- | ---: | ---: | ---: | ---: | ---: |
| First pass only | 7/18 | 18/18 | 14 | 9 | 2 |
| Two passes | 12/18 | 18/18 | 12 | 4 | 2 |

The second pass corrected five categories. Both modes missed the same two cases without asking for help.

- **S3** mentions a password and email address to rule them out as causes. The engine counts those words as account evidence and misses a checkout failure.
- **A3** lists the required skill as a future training goal. The first pass treats that phrase and the attached résumé as evidence of qualification. Its confidence stays above the threshold, so the second pass never checks the conflicting skill field.

These examples were written with knowledge of the rules to expose failure modes. They are synthetic development cases, with no independent sampling or sealed holdout. The [case report](eval/challenge-results.json) scores category and exact policy flag sets, excluding priority and real-world consequences. A correct flag set can coexist with a wrong category.

### Reproduce the report

The [live demo](https://phatcobra.github.io/anyqueue-ai/) displays aggregate results and accepts no uploads. For a local rebuild in a disposable checkout, run these commands. They replace the generated fixtures, both evaluation reports and the dashboard.

```sh
python -m anyqueue.generate
python -m anyqueue.evaluate
python -m anyqueue.challenge
python -m anyqueue.dashboard
```

Open [`dashboard/index.html`](dashboard/index.html) in a browser. The HTML works offline and covers only the 3,000 generated examples. The CLI's `--data` argument only changes that run's audit.

The [scenario tables](anyqueue/scenarios/) record the original fictional fixtures' template choices, wording variants, priority phrases and field values. The generator renders text and derives flags from those parameters without randomness or classifier output. Tests rebuild the CSV and JSONL files in a temporary directory and compare them with the checked-in versions after normalizing line endings. Shorter runs take a prefix of the published sequence. Beyond 1,000 items per queue, the generator reuses scenarios with fresh IDs. Repetition adds no new evidence.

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

The template provisions no HTTP endpoint. For an authorized test endpoint only, set `ANYQUEUE_TRUSTED_HOST` to its independently approved DNS name and `ANYQUEUE_FUNCTION_URL` to an HTTPS URL on that exact host. Then `python proof/check_deployment.py --live` posts one fictional batch over port 443 with certificate verification. The check rejects credentials, query strings, fragments and redirects. It accepts only an HTTP 200 response of at most 64 KiB with the expected result. See [environment settings](.env.example). Keep endpoint details private.

## Project information

Read the [contribution guide](CONTRIBUTING.md), [code of conduct](CODE_OF_CONDUCT.md), [security policy](SECURITY.md) and [rights notice](LICENSE). This public portfolio project reserves all rights.
