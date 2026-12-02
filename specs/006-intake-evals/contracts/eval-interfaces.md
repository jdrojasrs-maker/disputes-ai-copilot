# Contract: evaluation interfaces

The evaluation exposes a command line, three file formats and a report. None of it is part of the
service's HTTP API. (All values in examples are synthetic.)

## Command line

Run from the repository root, with the service's own settings (`LLM_PROVIDER` and that provider's
variables, from the environment or a local `.env`).

```text
uv run python -m evals.run_intake [--runs 3] [--max-failure-rate 0.10]
                                  [--dataset evals/datasets/intake-v1.jsonl]
                                  [--prices evals/prices.json] [--output PATH]
uv run python -m evals.report RESULTS.jsonl [--prices evals/prices.json]
                                  [--max-failure-rate 0.10]
```

| Option | Default | Meaning |
|---|---|---|
| `--runs` | 3 | Times each case is run (at least 1) |
| `--max-failure-rate` | 0.10 | Share of provider failures above which the run is invalid; a fraction between 0 and 1 (0.10 is 10%) |
| `--dataset` | the `intake-v1` file | Dataset to run |
| `--prices` | `evals/prices.json` | Price table |
| `--output` | `evals/results/intake-<UTC timestamp>.jsonl` | Results file to write |

`evals.report` rebuilds the report from a results file without calling any model. The failure
threshold in the run header is used unless `--max-failure-rate` overrides it.

Exit codes: `0` valid run; `1` invalid run (too many provider failures); `2` not run (the `CI`
environment variable is set, the model is not configured, the dataset or price table is invalid, or
a bad option). Nothing the command prints or writes contains a key.

## Dataset line (`*.jsonl`)

Accepted case:

```json
{"id": "clean-01", "kind": "intake", "category": "clean",
 "message": "Hola, me cobraron dos veces la transacción TX-1001. Soy el cliente C-100. El valor fue 45.000 pesos colombianos y el segundo cobro es un duplicado.",
 "expected_outcome": "accepted",
 "expected_fields": {"transaction_id": "TX-1001", "customer_id": "C-100", "amount": "45000.00",
                     "currency": "COP", "reason": "duplicate_charge"}}
```

Rejected case (no `expected_fields`):

```json
{"id": "missing-01", "kind": "intake", "category": "missing_data",
 "message": "Hola, me cobraron dos veces la transacción TX-1001 y quiero reclamarlo. El valor fue 45.000 pesos colombianos.",
 "expected_outcome": "missing_fields"}
```

One object per line, no blank lines, no unknown keys. A defect is reported with the line number or
the case id.

## Results file (`*.jsonl`)

First line:

```json
{"type": "run", "schema": 1, "provider": "azure_openai", "dataset": "intake-v1",
 "dataset_fingerprint": "0123456789ab", "runs": 3, "max_failure_rate": 0.1,
 "started_at": "2026-12-02T15:00:00Z", "skipped_cases": 0}
```

Then one line per call:

```json
{"type": "call", "case_id": "clean-01", "run": 1, "category": "clean", "kind": "intake",
 "expected_outcome": "accepted",
 "expected_fields": {"transaction_id": "TX-1001", "customer_id": "C-100", "amount": "45000.00",
                     "currency": "COP", "reason": "duplicate_charge"},
 "status": 201, "actual": "created",
 "created": {"transaction_id": "TX-1001", "customer_id": "C-100", "amount": "45000",
             "currency": "COP", "reason": "duplicate_charge"},
 "latency_ms": 1234.5,
 "usage": {"input_tokens": 326, "output_tokens": 34}, "model": "model-id-as-reported",
 "stop_reason": "completed", "model_text": "{...}", "llm_error": null}
```

A call whose model client raised an error has `llm_error` set to the exception class name (for
example `"LLMRateLimitError"`), `actual` set to the service's code (for example
`"llm_rate_limited"`), and `usage`, `model`, `stop_reason` and `model_text` set to null. Scoring
treats `LLMAuthenticationError`, `LLMRateLimitError`, `LLMProviderUnavailableError` and
`LLMTimeoutError` as provider failures (not graded); any other `llm_error` (`LLMBadRequestError`,
`LLMError`) is a provider refusal, graded as a miss. No line contains an exception message,
a key or a header.

## Price table (`evals/prices.json`)

```json
{"prices": [
  {"model": "model-id-as-reported", "currency": "USD",
   "input_per_million": "0.00", "output_per_million": "0.00",
   "price_read_on": "2026-12-02", "source_url": "https://example.invalid/official-pricing-page",
   "notes": "optional free text"}
]}
```

The values above are placeholders, not prices. The committed file starts as `{"prices": []}`.
`model` must equal the model id the provider reports in its answers. Prices are strings (exact
decimals), greater than 0.

## Report layout

Printed as Markdown so it can be copied into the evidence document. Sections, in order:

1. **Run**: provider, models seen, dataset name and fingerprint, runs, cases, cases of other kinds
   skipped, calls attempted, and the verdict: *valid* or *INVALID (n of m calls failed: x%, above the y% limit)*.
2. **Provider failures and refusals**: failures (count, rate, class names with their counts) and,
   apart, provider refusals (count, class names with their counts; graded as misses).
3. **Accuracy** (omitted for an invalid run, replaced by a line saying so): outcome and fields, each
   as `hits/graded = percentage`, overall and per category; the share of cases right in every run
   for each.
4. **Unstable cases**: `case-id: outcome 2/3` (and `fields 2/3` when it applies); cases listed
   as incomplete or not graded.
5. **Wrong calls**: case id, run, expected, actual.
6. **Latency** (completed calls): median, 95th percentile, maximum, with the note that the 95th
   percentile over few samples is only indicative and that latency is measured in process.
7. **Cost**: total and per-call average, the price entry used with its date and source; or "cost
   cannot be computed for model X: no price entry".

For an invalid run, latency and cost are printed marked "from an invalid run".
