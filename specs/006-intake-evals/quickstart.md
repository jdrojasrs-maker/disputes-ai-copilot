# Quickstart: validating the intake evaluation

Prerequisites: `uv sync`. Sections 1 and 2 need no key and no network. Section 3 calls a real
model, costs a small amount on your own account, and is manual.

## 1. Automated proof (no key, no network)

```text
uv run pytest tests/test_evals_dataset.py tests/test_evals_scoring.py
uv run pytest
uv run ruff check .
```

Expected: the 5 new tests pass, the whole suite passes (the existing 468 tests are untouched) and
ruff is clean. The evaluation tests use `FakeLLMClient`; the network guard in `tests/conftest.py`
fails any test that reaches a remote host. Nothing under `src/` changed.

## 2. Look at the report with no model

```text
uv run python -m evals.report path/to/a-results-file.jsonl
```

Use a results file made by a test run or a hand-written sample to see the report layout described
in [contracts/eval-interfaces.md](contracts/eval-interfaces.md). The same input always gives the same
output.

## 3. The one real run (manual evidence, never in CI)

1. Put your real settings in your local `.env` (never committed): `LLM_PROVIDER` and that
   provider's variables from `.env.example`.
2. Read the model's price from the provider's **official pricing page**, today, and add one entry
   to `evals/prices.json` with the date and the link (see the contract). The `model` must be the
   id the provider reports in its answers; if you do not know it yet, run once, read the model in
   the report, add the entry and run `evals.report` again on the same results file.
3. Run: `uv run python -m evals.run_intake` (90 calls with the defaults).
4. If the run is valid, copy the results file to `docs/evidence/`, write the evidence document
   there (date, provider, model, runs, dataset name and fingerprint, the report tables, and what
   the run does not show, see research R12) and only then add the figures to the README with the
   same values and the date. If the run is invalid (more than 10% provider failures), do not
   publish it: wait and run again.

This run measures one provider and one model on 30 synthetic messages. It does not compare models
and it does not tune the prompt.
