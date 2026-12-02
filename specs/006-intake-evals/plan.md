# Implementation Plan: Evaluation of Dispute Intake

**Branch**: `docs/spec-kit-006-evals` (spec and plan); the code branch is not yet created | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/006-intake-evals/spec.md`

## Summary

Add a measuring tool for `POST /disputes/intake`, outside the service: a new `evals/` package at the
repository root with a versioned dataset of 30 synthetic cases, a runner and a report. The runner
calls the real endpoint in process (FastAPI's `TestClient`) with a real model, several times per
case, through a thin recording wrapper around the existing `LLMClient`. The wrapper captures what
the API response does not carry: the token usage, the model that answered, and whether the
provider failed. Each call becomes one line of a results file. A separate step turns that file into
the report: outcome accuracy and field accuracy (overall and per category), the share of cases
right in every run, the unstable cases, provider failures counted apart, latency (median, 95th
percentile, maximum) and cost from a price table kept in the repository.

Grading is plain code with exact comparison. A run with more than 10% provider failures is marked
invalid and prints no accuracy percentage. Real runs never happen in CI: CI runs 5 tests with the
simulated model that guard the dataset format and the rules that decide what is published.

The service does not change: no file under `src/` is touched. No new dependency: JSON (not YAML)
for the price table, the standard library for files, hashing and arithmetic.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: Pydantic v2 (existing) to validate the dataset, the results records and the price table. Standard library for the rest (`json`, `hashlib`, `decimal`, `statistics`, `argparse`, `time`, `asyncio`). **No new dependency.** The price table is JSON precisely to avoid adding a YAML library (research R1).

**Storage**: Plain files. The dataset (JSONL) and the price table (JSON) are committed. Results files (JSONL) are written by the runner; the one of the documented run is committed with the evidence.

**Testing**: pytest with the existing `client`-style setup, `FakeLLMClient` and the autouse network guard (it stays on). 5 test functions (see "Test plan").

**Target Platform**: Windows dev machine for the real run (manual); Linux CI for the tests.

**Project Type**: Single Python project; the evals are a second top-level package next to `src/`, not part of the shipped service or the Docker image.

**Performance Goals**: None for the code. The tool measures the service's latency; it is not itself tuned.

**Constraints**: No service behavior change; no real model call in tests or CI; no key, no provider error text and no real data in any file the tool writes; sequential calls, no retry, no pacing; the real run is paid and manual.

**Scale/Scope**: 30 cases, 3 runs by default, so 90 calls per real run. About 6 small modules, one dataset file, one price file, 2 test files.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design.*

| Principle | Status | How |
|---|---|---|
| I. Tests first, focused | Pass | 5 test functions, red then green, each explainable line by line; far below the ~15 limit. Confirmed on 2026-12-01 (spec, FR-028). Lower-risk checks go to a list (see "Test plan") |
| II. Valid state transitions | N/A | No dispute rule is touched |
| III. Synthetic data only | Pass | All 30 messages are synthetic; the results file keeps no key, no provider error text and no real data (tested, FR-015); the price table has public prices only |
| IV. Validate at the boundary | Pass | The three files the tool reads (dataset, results, prices) are validated by Pydantic models before use, with errors that name the case, the line or the entry |
| V. Independent service | Pass | Bank is not involved; the tool only calls this service's own endpoint |
| VI. Honest documentation | Pass | The README states a figure only after one real run is documented, with its date and limits. Until then it contains no accuracy, latency or cost figure |
| Technical Constraints: new core dependency | Pass | None added (JSON instead of YAML, research R1). One config change: pytest and ruff must find the new top-level `evals` package (research R10); it is tooling, not a dependency |

No violations; Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/006-intake-evals/
├── plan.md              # This file
├── research.md          # Phase 0: decisions, alternatives, what is not verified
├── data-model.md        # Phase 1: case, record, grade, metrics, price entry
├── quickstart.md        # Phase 1: how to prove it works, and how to make the real run
├── contracts/
│   └── eval-interfaces.md   # Phase 1: command line, file formats, report layout, exit codes
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks) - not created here
```

### Source Code (repository root)

```text
evals/                          # NEW: not part of the service, not in the Docker image
├── __init__.py
├── dataset.py                  # Case model, loading, validation, fingerprint
├── datasets/
│   └── intake-v1.jsonl         # the 30 synthetic cases (owner writes the content)
├── prices.json                 # price table; starts with no entries (owner fills it on run day)
├── pricing.py                  # load and validate the price table, compute cost
├── records.py                  # CallRecord and RunHeader models; write/read the results file
├── scoring.py                  # grade one call; aggregate: accuracy, stability, validity, latency
├── report.py                   # turn the aggregated numbers into the text report (+ `python -m evals.report`)
└── run_intake.py               # the recording wrapper, the in-process run loop, the CLI

tests/
├── test_evals_dataset.py       # NEW: 1 function (parametrized): the dataset rules
├── test_evals_scoring.py       # NEW: 4 functions: grading, unstable case, cost, provider failures
└── (existing tests are not modified)

pyproject.toml                  # CHANGED: pytest pythonpath and ruff src also see the repo root
.gitignore                      # CHANGED: evals/results/ (scratch results files)
src/                            # UNCHANGED
```

**Structure Decision**: One flat package, one responsibility per module, with the logic that
decides numbers (`scoring.py`, `pricing.py`) separate from the part that touches the model
(`run_intake.py`) so the former is tested without any model. `report.py` reads only the results
file and the price table: it can be re-run any time and gives the same output (SC-004). The
service code is imported, never edited.

## Design

### The two steps

```text
python -m evals.run_intake   dataset + real model  ->  results file (one line per call)
python -m evals.report       results file + prices ->  report on screen
```

`run_intake` also prints the report at the end by calling the same code as `evals.report`, so one
command gives the whole result (SC-002), and the report can be regenerated later from the file.

### Run loop (`run_intake.py`)

1. Refuse to run if the `CI` environment variable is set (same guard as the manual scripts).
2. Load and validate the dataset (stops with the case or line named). Keep the cases of kind
   `intake`; count the others as skipped (FR-007).
3. Build the real client with `build_llm_client()` **before any call**; a `LLMConfigurationError`
   stops the run naming the setting, never its value (FR-014). Print the provider.
4. Wrap it in `RecordingClient`: it forwards `complete`, keeps the last answer (usage, model, stop
   reason, text), and if the call raises an `LLMError` it keeps only the class name, never the
   message, and re-raises (FR-012, FR-015).
5. Override `get_llm_client` and `get_repository` (a fresh in-memory repository for the run) and
   open `TestClient(app)`.
6. For each run number (outer loop) and each case (inner loop; run-major order spreads provider
   conditions over all cases): reset the recorder, time `client.post("/disputes/intake", ...)`
   with `time.perf_counter()`, build a `CallRecord` from the HTTP response and the recorder, and
   append it to the results file right away (a crashed run keeps what it did).
7. Calls are sequential; there is no retry and no pacing (spec, Assumptions).
8. Print the report; exit 0 if the run is valid, 1 if invalid, 2 on a configuration or usage error.

### Grading and aggregation (`scoring.py`, pure functions)

- `grade_call(record)`: a provider failure (one of the four) is not graded; a provider refusal is
  graded as a miss. Otherwise, **outcome right** when the
  expected outcome is `accepted` and the actual is `created`, or when the expected is a rejection
  code and the actual is that same code. **Fields right** (only for cases expected `accepted`):
  actual `created` and the five fields equal, the amount compared as a `Decimal` (`45000` equals
  `45000.00`). A case expected `accepted` that got an error is outcome wrong and fields wrong.
- `summarize(records)`: totals, per-category accuracy, the "right in every run" share, the unstable
  cases with their count, the provider failures, the validity of the run, latency and token totals.
- Latency percentiles use the nearest-rank method (research R5). Cost uses `pricing.py`.

### Provider failures and validity

The recorder keeps the class name of any `LLMError` the model client raises (`llm_error` in the
record). Scoring then splits them with one named constant, `PROVIDER_FAILURES`: authentication,
rate limit, timeout and provider unavailable. A call with one of those four is a **provider
failure**: it is recorded, counted apart, and excluded from every denominator, from latency and
from the "right in every run" share of its case. Any other `LLMError` (a bad-request error, the
base error the Azure adapter raises for an answer with no text) is a **provider refusal**: a
provider's content filter can produce it, and the prompt-injection cases are the likeliest to be
blocked, so it is graded as a miss, counted and listed apart, and does not count toward the
threshold (research R4). The failure rate is `failures / calls attempted`. The run is **invalid** when
that rate is **strictly greater** than the threshold (default 0.10, parameter
`--max-failure-rate`). For an invalid run the report prints no accuracy percentage (FR-022); it
still prints the failure count and, marked as coming from an invalid run, latency and cost.

### Test plan (5 functions; owner explains each line)

Written first, red then green. They use the real app and `FakeLLMClient` (no network); to be red for
the right reason the modules first exist as stubs that raise `NotImplementedError`.

| # | Test | Covers |
|---|---|---|
| 1 | `test_evals_dataset.py`, one parametrized function: the real file is accepted (the 30 cases and the 8 category counts are checked once by hand in task T011, not asserted in the test, so a later feature that adds cases of another kind does not break it), and each defect is refused naming the case or line (repeated id, unknown category, accepted case missing a field, rejected case carrying fields, an expected value not written in the message, an accepted pair absent from the sample data, an invalid JSON line) | US1, FR-001..FR-008, SC-001 |
| 2 | Grading: through the runner with the fake model, one case answered right and one with a wrong currency: outcome right and fields right for the first; outcome right and fields wrong for the second; a case expected to be rejected, answered with another code, is outcome wrong and is not in the fields denominator | US2, FR-016..FR-018 |
| 3 | An unstable case: the fake answers right, wrong, right for the same case: listed as 2/3; contributes 2 hits and 1 miss to the accuracy; is not in the "right in every run" share | US3, FR-018, FR-019 |
| 4 | Cost: known tokens and a known price entry give the total and the per-call average computed by hand; a model without an entry gives "cannot be computed" and no figure; an entry without a date or link is refused | US4, FR-024, FR-025 |
| 5 | Provider failures and refusals, parametrized: the fake raises errors that carry a marker string on some of 10 calls. With `LLMRateLimitError`: 1 failure at threshold 0.10 is valid, 2 at 0.10 is invalid, 2 at 0.25 is valid. With the base `LLMError` (a refusal, as a blocked answer): 3 of 10 stay graded as misses and the run stays valid. Failures are in no denominator and refusals are; the marker appears nowhere in the records or the report; an invalid run prints no accuracy percentage | US3, FR-015, FR-020, FR-022, SC-005, SC-005a |