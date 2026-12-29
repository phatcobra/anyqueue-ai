# Contributing to AnyQueue

Start with a routing decision that you can reproduce. A useful report might show that an invented invoice reaches the right category yet bypasses a required human check. Include the expected policy flag and the observed decision so a reviewer can tell which step went wrong. Read the [code of conduct](CODE_OF_CONDUCT.md) and [rights notice](LICENSE) before participating.

## Setup

Use a clean checkout and run commands from the repository root. The standard library is enough to process the included packs. Use the Python version in `.python-version` and uv for the same developer tools as CI.

```sh
uv sync --locked --extra dev --no-install-project
uv run --no-sync python -m anyqueue.cli --pack support
uv run --no-sync python -m anyqueue.cli --pack invoices --mode single
```

The CLI writes a local audit file under `output/`. Another run of the same pack can replace it. Leave those files out of commits. Use the supplied synthetic examples or make up new ones. Keep real tickets, applications, invoices and deployment details out of discussions and fixtures. Report sensitive problems through the [security policy](SECURITY.md).

## Code style

Put queue vocabulary and policy settings in the pack JSON. Keep classification and review decisions separate so a correct category never cancels a policy flag. Preserve the distinction between the first pass and the optional second pass. Both use fixed rules. Explain changes to confidence thresholds in terms of the items that move between paths.

Use descriptive names and type annotations for new interfaces. Keep tests independent of network access, wall clock timing and cloud credentials. Where a threshold changes, test values just below it, at it and just above it. For a pack change, check another queue for unintended effects.

## Tests

```sh
uv run --no-sync ruff check .
uv run --no-sync python -m mypy
uv run --no-sync python -m pytest -q --cov=anyqueue --cov-report=term-missing
uv run --no-sync python proof/check_deployment.py
```

For changes to the evaluation, run the following in a disposable checkout. The generator rewrites the sample data, and the next commands rebuild the metrics and dashboard.

```sh
python -m anyqueue.generate
python -m anyqueue.evaluate
python -m anyqueue.challenge
python -m anyqueue.dashboard
```

Open [the dashboard](dashboard/index.html) on a narrow screen and a desktop. Compare category accuracy, second-pass frequency and review counts with the saved results. Explain changes in the totals. Timing varies by machine. Label cost and time savings as estimates and disclose overlap between the synthetic examples and the rules.

Keep [handwritten cases](examples/unfamiliar.jsonl) separate from the [template recipes](anyqueue/scenarios/). Give each case a unique ID, a fictional item and a separate expected category and flag list. Review [the case report](eval/challenge-results.json) for errors that bypassed human review. When adding cases, update the counts in the README and the challenge test. Describe why the expected labels follow from the facts. Publishing a new example makes it a development case.

## Pull requests

Open a [bug report](.github/ISSUE_TEMPLATE/bug_report.md) or [feature request](.github/ISSUE_TEMPLATE/feature_request.md) for substantial changes. Work on a branch, keep each change focused and add a regression test. Describe the previous behavior, the fix, the commands you ran and any checks you skipped. Review the staged diff for unrelated generated changes. CI publishes the reviewed dashboard file from the main branch after the checks pass. No cloud deployment is needed to contribute.
