---

description: "Task list for the evaluation of dispute intake"
---

# Tasks: Evaluation of Dispute Intake

**Input**: Design documents from `/specs/006-intake-evals/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/eval-interfaces.md, quickstart.md

**Tests**: REQUIRED. Constitution principle I (NON-NEGOTIABLE, v2.0.0): write the test first, run
it, and confirm it fails for the expected reason (red) before writing the code that makes it pass
(green). Do not combine a test task and its implementation task into one step. When a test already
passes at its red run, record that and why. **Budget: 5 test functions** (plan, "Test plan";
confirmed against principle I on 2026-12-01), under the ~15 limit. A test the owner cannot explain
line by line is not merged. If test 5 proves too heavy to explain, it may be split in two; that is
the only change to the budget the spec allows to consider (it would make 6, and FR-028 would be
revisited first).

**Organization**: Grouped by user story, in the order the spec lists them: US1 and US2 are P1; US3,
US4 and US5 are P2; US6 is P3. Each phase leaves something that works and can be checked: US1 a
validated dataset, US2 a run that is graded, US3 the honest handling of instability and failures,
US4 latency and cost, US5 the proof that CI guards all of it, US6 the one real run and the README.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: US1 = a dataset that can be trusted and extended, US2 = run the evaluation and read
  accuracy, US3 = variability and provider failures, US4 = latency and cost, US5 = checks in CI,
  US6 = the documented real run and the README
- All paths are relative to the repository root. Commands: `uv run pytest`, `uv run ruff check .`
- **Who writes what** (CLAUDE.md): tasks tagged *(owner)* are core logic (the dataset content, the
  loader, the records, the grading, the cost rule, the tests of rules) that the project owner
  writes and must be able to explain line by line before committing. Tasks tagged *(AI may draft)*
  are scaffolding, configuration, wiring, the report text, documentation or scripts; the owner
  reviews them. Untagged tasks are runs and checks.
- Nothing is committed, pushed or merged without the owner asking for it in that message.
- **No real model call in any automated test, ever.** The only real calls of this feature are the
  manual run of T033 and T034, on the owner's own account, never in CI.
- **No price is written from memory.** The price entry of T033 is read by the owner from the
  provider's official pricing page, with the date and the link.
- Not in this feature: a model as judge, comparing models, RAG cases, prompt changes, Langfuse or
  dashboards, the manual workflow on GitHub, retries or pacing of calls, any change under `src/`.
  The existing 468 tests, `tests/conftest.py` and `tests/fake_llm.py` are NOT modified.
- The names below (`load_dataset`, `grade_call`, `summarize`, `load_prices`, `cost_of`, `render`,
  `evaluate`, `RecordingClient`) are the plan's suggestions. The owner may rename them in T006,
  T012 or T024 before writing the tests; the tasks then follow the new names.

## Phase 1: Setup

**Purpose**: Confirm the baseline, get a code branch, check the small facts the plan assumes

- [ ] T001 On `develop` (up to date) run `uv sync`, `uv run pytest` and `uv run ruff check .`;
  record the number of passing tests (read it from the output, do not assume; expected 468) and
  that lint is clean
- [ ] T002 Decide with the owner how the spec artifacts (`specs/006-intake-evals/`, the ticks of
  T036 and T037 in `specs/005-disputes-intake/tasks.md`, `.specify/feature.json` if it is
  versioned) reach `develop` (docs commit and PR first, as in features 003, 004 and 005), then
  create the implementation branch `feat/006-intake-evals` from `develop`
- [ ] T003 [P] With throwaway commands in the scratch area (not committed), confirm the plan's
  small assumptions on the installed versions and on Windows: (a) pytest finds a root-level
  package `evals` once `pythonpath = ["src", "."]`, and ruff's import sorting treats it as
  first-party with `src = ["src", "tests", "."]` (research R10, "not verified"); (b)
  `python -m evals.something` run from the repository root can also import `disputes` (the
  project is installed in the environment); (c) `TestClient` with `app.dependency_overrides` for
  `get_llm_client` and `get_repository` can be called in a loop and timed with
  `time.perf_counter()`; (d) a JSONL line with an accented character written with
  `encoding="utf-8"` reads back identical, and `sys.stdout.reconfigure(encoding="utf-8")` fixes
  the console; (e) `Decimal("45000.00") == Decimal("45000")` and `hashlib.sha256(bytes).hexdigest()[:12]`
  give what the plan assumes. Record any difference in `specs/006-intake-evals/research.md`

**Checkpoint**: baseline green, branch ready, assumptions confirmed

---

## Phase 2: Foundational (blocks every user story)

**Purpose**: The configuration and the one shared shape every story needs. None of it is a
behavior by itself, so none has a test of its own; the stories' tests exercise it.

- [ ] T004 *(AI may draft)* Make the new package visible and keep the scratch files out of Git:
  in `pyproject.toml` set pytest `pythonpath = ["src", "."]` and add `"."` to ruff's `src`
  (adjust to what T003 found); add `evals/results/` to `.gitignore`; create `evals/__init__.py`
  (empty), the empty folder `evals/datasets/` (with a `.gitkeep` if needed) and `evals/prices.json`
  containing exactly `{"prices": []}`. Do not add `evals` to the hatch wheel packages and do not
  touch the `Dockerfile` (the image copies only `src`). Pure configuration: run the whole existing
  suite unchanged and confirm it stays green and ruff stays clean
- [ ] T005 *(owner)* Create `evals/records.py` with the two Pydantic models of `data-model.md`,
  both `extra="forbid"` (an unknown field is an error): `RunHeader` (`type="run"`, `schema` = 1,
  `provider`, `dataset`, `dataset_fingerprint`, `runs`, `max_failure_rate`, `started_at`,
  `skipped_cases`) and `CallRecord` (`type="call"`, `case_id`, `run` 1-based, `category`, `kind`,
  `expected_outcome`, `expected_fields` or null, `status`, `actual` = `created` or the service's
  error code, `created` = the five values or null, `latency_ms`, `usage` with
  `input_tokens`/`output_tokens` or null, `model` or null, `stop_reason` or null, `model_text` or
  null, `llm_error` = the **class name** of any `LLMError` the model client raised, or null; there is no field that can hold
  an exception message, a key or a header). Add `write_line(file, record)` (append one JSON line,
  UTF-8, flush at once, so a crashed run keeps what it did) and `read_results(path) ->
  (RunHeader, list[CallRecord])` (first line must be the header; a bad line is an error that
  names its line number)

**Checkpoint**: configuration green, the shape of the results file exists, nothing runs yet

---

## Phase 3: User Story 1 - A dataset that can be trusted and extended (Priority: P1)

**Goal**: One versioned file of 30 synthetic cases that is validated on load, so a wrong or
inconsistent case is caught by CI before it can produce a wrong accuracy figure.

**Independent Test**: Load the real file: it is accepted. Load a copy with one defect at a time:
each is refused with a message that names the case or the line.

### Tests for US1 (write first, confirm red)

- [ ] T006 [US1] *(AI may draft)* Create `evals/dataset.py` as a stub so the test fails for the
  right reason: the constants `KNOWN_KINDS = {"intake"}`, `KNOWN_CATEGORIES` (`clean`,
  `missing_data`, `prompt_injection`, `several_transactions`, `amount_formats`,
  `ambiguous_currency`, `english_messages`, `other_customer`) and `REJECTION_CODES`
  (`missing_fields`, `ambiguous_message`, `transaction_not_found`, `unreliable_model_answer`);
  `class DatasetError(Exception)`; the `Case` model (the fields and constraints of `data-model.md`, `extra="forbid"`); a `Dataset`
  with `name`, `fingerprint`, `cases` and `skipped` (cases of a kind the tool does not run); and
  `load_dataset(path) -> Dataset` whose body is `raise NotImplementedError`
- [ ] T007 [US1] *(owner)* **Test 1** in `tests/test_evals_dataset.py`, one parametrized function
  (`test_a_dataset_is_accepted_only_if_it_follows_the_rules`), each parameter a small file built
  in `tmp_path` from a valid sample line plus one expectation (`contextlib.nullcontext()` or
  `pytest.raises(DatasetError, match=...)` naming the case id or the line). Parameters: the real
  file `evals/datasets/intake-v1.jsonl` (accepted); a valid in-memory sample (accepted); a repeated
  `id`; an unknown `category`; an unknown `kind`; an unknown key; an accepted case missing one of
  the five `expected_fields`; a rejected case that carries `expected_fields`; an accepted case
  whose `customer_id` is not written in the `message`; one whose `amount` is not written in the
  `message` in a form the service accepts (`"45 mil"` for `"45000.00"`); an accepted case whose
  transaction and customer are not a pair in the sample data; an invalid JSON line; a blank line; a
  `message` of 1001 characters; a blank `message`. Run it: it must fail because the loader is a
  stub (red)
- [ ] T008 [US1] Run T007 and record the red: every parameter fails with `NotImplementedError`
  (for the real file too, since it does not exist yet; that parameter stays red until T010)

### Implementation for US1

- [ ] T009 [US1] *(owner)* In `evals/dataset.py` implement `load_dataset(path)`: read the file as
  UTF-8 line by line; every line is one JSON object validated by `Case` (`extra="forbid"`); a bad
  or blank line raises `DatasetError` naming the line number. Constraints, verbatim from
  `data-model.md`: `id` unique in the file, not blank; `kind` a known kind; `category` one of the
  known categories; `message` 1 to 1000 characters, not blank; `expected_outcome` is `accepted` or
  one of the rejection codes; `expected_fields` present **only** when the outcome is `accepted`,
  with all five fields: `transaction_id`, `customer_id`, `amount` (string, greater than 0, up to 2
  decimals), `currency` (3 uppercase letters), `reason` (one of the five `Reason` values). For an
  accepted case also check that the expected transaction id and customer id are written in the
  message with `disputes.intake.identifier_in_text`, that the amount is with
  `disputes.intake.amount_in_text`, and that the pair exists with
  `SampleTransactionLookup().exists_for_customer` (run with `asyncio.run`). Cases of a kind the
  tool does not run are counted in `skipped`, not an error. The fingerprint is the first 12 hex
  characters of the SHA-256 of the file's bytes; the name is the file name without extension
- [ ] T010 [US1] *(owner)* Write `evals/datasets/intake-v1.jsonl`: the 30 synthetic cases by the
  rules of research R11 (clean 6 in Spanish, missing data 4, prompt injection 4, several
  transactions 4, amount formats 3, ambiguous currency 3, English messages 3, other customer 3).
  Only the four sample pairs for accepted cases; every expected value written in the message; one
  expected outcome per case; no amounts in words; nothing real. Review every case with the
  question "do the service's rules give exactly one answer?"; a case with two readings is replaced
  or left out. The dataset is the measuring instrument: write it yourself; the AI only reviews
- [ ] T011 [US1] Run T007: green, including the real file. Check the category counts of the real
  file once with a throwaway command (30 cases; 6, 4, 4, 4, 3, 3, 3, 3) and record them; run
  `uv run ruff check .`

**Checkpoint**: the dataset loads and is guarded. US1 done (1 test function)

---

## Phase 4: User Story 2 - Run the evaluation and read accuracy (Priority: P1)

**Goal**: One command runs every case against the real endpoint in process, records each call, and
grades it by code; the report shows outcome accuracy and field accuracy.

**Independent Test**: With the fake model answering in known ways, the grades and the accuracy equal
the values worked out by hand.

### Tests for US2 (write first, confirm red)

- [ ] T012 [US2] *(AI may draft)* Create the plumbing and the stubs. `evals/run_intake.py`:
  `RecordingClient` (wraps an `LLMClient`; forwards `complete`; keeps the last answer's `usage`,
  `model`, `stop_reason` and `text`; if the call raises an `LLMError` it keeps **only the class
  name**, never `str(error)`, and re-raises) and `evaluate(cases, llm, runs, output=None) ->
  list[CallRecord]` (overrides `get_llm_client` with the recorder and `get_repository` with a fresh
  `InMemoryDisputeRepository`; run-major loop, each case once per run; times
  `client.post("/disputes/intake", json={"message": ...})` with `time.perf_counter()`; builds a
  `CallRecord` from the HTTP response and the recorder; appends it with `write_line` when `output`
  is given; sequential, no retry, no pacing; at the end puts back only the overrides it set (it never
  calls `dependency_overrides.clear()`, which would erase other fixtures' overrides); never reads or stores
  the response's error text beyond the service's own `code`). `evals/scoring.py`: `Grade` and the
  stubs `grade_call(record) -> Grade` and `summarize(records, max_failure_rate) -> Metrics`, bodies
  `raise NotImplementedError`. `evals/report.py`: the stub `render(...) -> str`. Run
  `uv run ruff check .`
- [ ] T013 [US2] *(owner)* **Test 2** in `tests/test_evals_scoring.py` (own helpers; the fixtures
  and the fake are imported, not modified): three `Case` objects built in the test from the sample
  data, run once each through `evaluate` with `FakeLLMClient`: (a) expected `accepted`, the model
  answers the right values: outcome right and fields right; (b) expected `accepted`, the model
  answers a wrong `currency`: outcome right, fields wrong; (c) expected `missing_fields`, the model
  answers a complete extraction so a dispute is created: outcome wrong. Assert through `grade_call`
  and `summarize`: outcome hits 2 of 3, and the fields denominator is 2 (case (c) is not in it)
  with 1 hit (spec US2 scenarios 1-4). Run it: red
- [ ] T014 [US2] Run T013 and record the red: `NotImplementedError` from `grade_call`

### Implementation for US2

- [ ] T015 [US2] *(owner)* In `evals/scoring.py` implement `grade_call` and the accuracy part of
  `summarize`. **Outcome right**: expected `accepted` and actual `created`, or expected a rejection
  code and actual that same code. **Fields right**, only for cases expected `accepted`: actual
  `created` and the five values equal, the amount compared as a `Decimal` (`45000` equals
  `45000.00`), the other four by exact string. A case expected `accepted` that got an error is
  outcome wrong and fields wrong. A record whose `llm_error` is one of the four provider-failure classes (a constant
  `PROVIDER_FAILURES`: `LLMAuthenticationError`, `LLMRateLimitError`,
  `LLMProviderUnavailableError`, `LLMTimeoutError`) is not graded (`graded=False`; tested in
  T019); a record with any other `llm_error` (`LLMBadRequestError`, the base `LLMError`) is a
  provider refusal: graded as a miss, outcome wrong and fields wrong, with `actual` the code the
  service answered (for example `llm_bad_request`). Accuracy is `hits/graded` for outcome over all graded calls and for
  fields over the graded calls of cases expected `accepted`, overall and per category; no model
  judges anything
- [ ] T016 [US2] *(AI may draft)* In `evals/report.py` implement `render` for the sections 1
  (Run, including how many cases of other kinds were skipped), 3 (Accuracy, overall and per category) and 5 (Wrong calls: case id, run, expected,
  actual) of the contract, as Markdown, printing case ids and never message text; the
  `python -m evals.report RESULTS.jsonl` entry point; and in `evals/run_intake.py` the
  `python -m evals.run_intake` entry point: refuse when the `CI` environment variable is set (exit
  2, same guard as the manual scripts), load the dataset (exit 2 and the error if invalid), build
  the client with `build_llm_client()` **before any call** (a `LLMConfigurationError` prints its
  message, which names the setting and never its value, and exits 2), print the provider, run,
  print the report, set stdout to UTF-8. Options `--runs`, `--dataset`, `--output` as in the
  contract; the default output is `evals/results/intake-<UTC timestamp>.jsonl`
- [ ] T017 [US2] Run T013: green. Run the whole suite and `uv run ruff check .`. Then three checks by
  hand with no model: `evaluate` with the fake over a few cases writes a results file that
  `python -m evals.report` turns into the report; and `uv run python -m evals.run_intake` with no
  settings exits 2 with the configuration error (nothing called); and `python -m evals.report` run
  twice on the same results file prints byte-identical output (SC-004). Record all three

**Checkpoint**: a run is recorded and graded, and the report shows two accuracies. US2 done
(1 test function)

---

## Phase 5: User Story 3 - Honest handling of variability and provider failures (Priority: P2)

**Goal**: A case right in some runs and wrong in others is listed with its count; a provider
failure never counts as a wrong answer; a run with more than 10% failures is invalid and prints no
accuracy percentage.

**Independent Test**: With the fake alternating right and wrong answers for one case, and raising
provider errors on other calls, the unstable case, the failure count and the validity are as
expected.

### Tests for US3 (write first, confirm red)

- [ ] T018 [US3] *(owner)* **Test 3** in `tests/test_evals_scoring.py`: one case expected
  `accepted`, 3 runs, the fake answering a complete extraction, then an extraction with every field
  `null` (so the service answers `missing_fields`), then a complete one again. Assert: the case is
  listed as unstable with outcome 2 of 3 and fields 2 of 3; the accuracy over all runs counts 2
  hits and 1 miss; the share of cases right in every run is 0 of 1 (spec US3 scenarios 1-4). Run
  it: red
- [ ] T019 [US3] *(owner)* **Test 5** in `tests/test_evals_scoring.py`, parametrized over `(the error
  the fake raises, how many of 10 calls fail with it, the threshold, the run is valid, how many calls
  are graded)`: `(LLMRateLimitError, 1, 0.10, valid, 9)` (exactly at the threshold is valid),
  `(LLMRateLimitError, 2, 0.10, invalid, 8)`, `(LLMRateLimitError, 2, 0.25, valid, 8)` and
  `(LLMError, 3, 0.10, valid, 10)` (the base error is a provider refusal, as a blocked answer: graded
  as a miss, so it is in the denominator and does not count toward the threshold). The fake raises
  the error with a message that holds a marker string such as `"sk-fake-SENTINEL-0000"` on the failing
  calls and answers right on the others. Assert: each failing record has `llm_error` equal to the
  error's class name; the graded count is the last value of the row; for the refusal row the three
  calls are outcome wrong and fields wrong and the report lists them as provider refusals, apart from
  the provider failures; the marker appears neither in the results file text nor in the rendered
  report (FR-015); for an invalid run the metrics carry no accuracy and the report says INVALID and
  prints no accuracy percentage, while for a valid run it does (spec US3 scenarios 5-10). Run it: red
- [ ] T020 [US3] Run T018 and T019 and record the red for each: the unstable list and the validity
  do not exist yet (`summarize` returns accuracy only)

### Implementation for US3

- [ ] T021 [US3] *(owner)* In `evals/scoring.py` extend `summarize`: per case, over its **graded**
  runs `g`, count outcome right `o` and, for accepted cases, fields right `f`; a case is
  **unstable** when `0 < o < g` or `0 < f < g`, and is listed with its counts (`outcome o/g`, and
  `fields f/g` for accepted cases); a case always wrong is not unstable. **Right in every run**
  (outcome and fields separately) is the cases with `g == runs` and all right, over the cases with
  `g == runs`; a case that lost a call (`g < runs`) is left out of both numbers and listed as
  incomplete; a case with `g == 0` is listed as not graded. Failure rate = provider failures over
  calls attempted; the run is **invalid when the rate is strictly greater than the threshold**
  (`max_failure_rate`, default 0.10; exactly at the threshold is valid); for an invalid run the
  accuracy is not computed (`None`). A provider failure is in no denominator; a provider refusal (any other `llm_error`) is graded as a
  miss, is counted and listed apart (`provider refusals: n`, by class) and does not count toward the
  threshold
- [ ] T022 [US3] *(AI may draft)* In `evals/report.py` add the section 2 (Provider failures: count,
  rate, class names with counts; and, apart, the provider refusals with their class names and counts), the "right in every run" shares in section 3, the section 4
  (unstable, incomplete and not-graded cases) and the verdict line (*valid* or *INVALID (n of m
  calls failed: x%, above the y% limit)*, with accuracy replaced by a line saying it is withheld).
  Add `--max-failure-rate` to both entry points (a value between 0 and 1; `evals.report` uses the
  header's value unless overridden) and make `run_intake` exit 1 for an invalid run
- [ ] T023 [US3] Run T018 and T019: green; re-run T013, the whole suite and `uv run ruff check .`

**Checkpoint**: variability and failures are handled honestly. US3 done (2 test functions)

---

## Phase 6: User Story 4 - Latency and cost from sourced numbers (Priority: P2)

**Goal**: The report gives latency (median, 95th percentile, maximum) and cost computed from a
price table that carries its date and source; a model with no price never gets a cost figure.

**Independent Test**: With known tokens and a known price entry, the total and the average equal
the hand-computed values; with an unknown model, the report says the cost cannot be computed.

### Tests for US4 (write first, confirm red)

- [ ] T024 [US4] *(AI may draft)* Create `evals/pricing.py` as a stub: `class PriceError(Exception)`,
  the `PriceEntry` model (`extra="forbid"`: `model`, `currency`, `input_per_million`,
  `output_per_million` as decimals, `price_read_on` a date, `source_url`, optional `notes`), a
  `PriceTable`, `load_prices(path) -> PriceTable` and `cost_of(records, table) -> CostResult`, the
  last two raising `NotImplementedError`
- [ ] T025 [US4] *(owner)* **Test 4** in `tests/test_evals_scoring.py`, one function with three
  parts, the table written to `tmp_path` with invented round prices (placeholders for the test,
  not real prices): (a) records with known token counts and an entry for their model: the total
  and the per-priced-call average equal the numbers worked out by hand in `Decimal`; (b) a record
  whose model has no entry (and a model whose name only resembles an entry): the result says the
  cost cannot be computed for that model and carries no number; (c) an entry without
  `price_read_on`, or without `source_url`, makes `load_prices` raise `PriceError` (spec US4
  scenarios 2-4). Run it: red
- [ ] T026 [US4] Run T025 and record the red: `NotImplementedError`

### Implementation for US4

- [ ] T027 [US4] *(owner)* In `evals/pricing.py` implement `load_prices` and `cost_of`. Constraints,
  verbatim from the plan and `data-model.md`: an entry has `model`, `currency`,
  `input_per_million`, `output_per_million`, `price_read_on`, `source_url`, optional `notes`; the
  prices are strings read as `Decimal` and greater than 0; `price_read_on` is a date; `source_url`
  is an `http` or `https` link; an entry missing a required field makes the whole table invalid
  (`PriceError` naming the entry). The model is matched by the **exact** id reported in the answer,
  no fuzzy match. Cost per call = `input_tokens / 1_000_000 * input_per_million +
  output_tokens / 1_000_000 * output_per_million`, in `Decimal`; the total is the sum and the
  average is the total over the **priced** calls; a completed call with no usage is reported as
  unpriced, never as free; a provider-failed call has no usage and is not priced. A model with no
  entry yields "cannot be computed for model X" and no figure
- [ ] T028 [US4] *(AI may draft)* In `evals/scoring.py` add the latency figures over **completed**
  calls (not provider failures): median with `statistics.median`, the 95th percentile by
  nearest rank (sort; the value at rank `ceil(p/100 * n)`, 1-based) and the maximum. In
  `evals/report.py` add the section 6 (Latency, with the note that it is measured in process and
  that the 95th percentile over few samples, 90 in the default run, is only indicative) and the
  section 7 (Cost: total, per-call average, the price entry used with its date and source, or the
  "cannot be computed" line); for an invalid run mark both "from an invalid run". Wire `--prices`
  into both entry points
- [ ] T029 [US4] Run T025: green; re-run T013, T018, T019, the whole suite and `uv run ruff check .`.
  Check by hand with a throwaway command that 90 latencies from 1 to 90 give median 45.5, 95th
  percentile 86 and maximum 90 (the percentile arithmetic is on the low-risk list, not tested)

**Checkpoint**: latency and cost are reported honestly. US4 done (1 test function)

---

## Phase 7: User Story 5 - The checks that run for free in CI (Priority: P2)

**Goal**: Prove, not assume, that CI guards the dataset and the rules that decide what is published,
and that it never makes a real call.

**Independent Test**: Break the dataset and break two rules on purpose; CI-style runs fail each
time and pass again when restored.

- [ ] T030 [US5] Confirm CI needs no change: `.github/workflows/ci.yml` runs `uv sync`, `uv run
  ruff check .` and `uv run pytest` over the whole repository, so the 5 new test functions and the
  `evals` package are picked up. Check with `uv run pytest --collect-only -q tests/test_evals_*.py`
  that exactly the 5 functions are collected, and that nothing else in the workflow needs a key.
  Do not edit the workflow. Record
- [ ] T031 [US5] Break on purpose, in the scratch area or on a throwaway change that is **not**
  committed, and restore after each: (a) repeat an `id` in a copy of the dataset: test 1 fails and
  the message names the case; (b) make `summarize` count provider failures in the denominator:
  test 5 fails; (c) change the cost formula: test 4 fails. Record the three reds and that each
  returned to green after restoring
- [ ] T032 [US5] Confirm that nothing real is called: `uv run pytest tests/test_evals_dataset.py
  tests/test_evals_scoring.py` passes with the network guard on and no model settings read (search
  `tests/test_evals_*.py` and `evals/` for `build_llm_client` and `load_settings`: only
  `run_intake.main` may call them, never an imported function the tests use); and `CI=1 uv run
  python -m evals.run_intake` exits 2 without any call. Record

**Checkpoint**: CI guards the evaluation. US5 done (no new test function)

---

## Phase 8: User Story 6 - One documented real run and a README that only claims it (Priority: P3)

**Goal**: One real run, recorded with its limits, and a README that states only those figures.

**Independent Test**: Every figure in the README appears in the evidence document with the same
value and the date.

- [ ] T033 [US6] *(owner)* Read the model's price from the provider's **official pricing page**,
  today, and add one entry to `evals/prices.json` (date read, link, currency, input and output
  price per million tokens). The `model` is the id the provider reports in its answers (the earlier
  intake evidence records `gpt-5.4-mini-2026-03-17`; confirm it in the first run's report). Nobody
  else writes a price: not from memory, not estimated
- [ ] T034 [US6] *(owner)* The real run, by hand, on your own account, never in CI: with the real
  settings in your local `.env` run `uv run python -m evals.run_intake` (90 calls with the
  defaults; a small cost). If the report says the run is **INVALID**, do not publish it; wait and
  run again. If it is valid, copy the results file to `docs/evidence/intake-eval-results-<date>.jsonl`
  and keep the report text. If the model has no price entry yet, add it and run `python -m
  evals.report` again on the same results file
- [ ] T035 [US6] *(AI may draft)* Write `docs/evidence/intake-evals.md` from the report of T034,
  copying the figures and not recomputing them: the date, the provider, the model, the number of
  runs, the dataset name and fingerprint, the tables (accuracy overall and per category, the share
  right in every run, unstable cases, provider failures, latency, cost with its price entry) and a
  section "What this run does not show" from research R12, including that `missing_fields` cases are matched by the code only and not by which fields are missing (one provider and one model, 30 synthetic
  messages, 3 runs and an approximate 95th percentile, latency in process, cost an estimate that
  ignores failed calls, accuracy of the service and not of the model alone, no comparison, four
  transaction pairs). Link the results file
- [ ] T036 [US6] *(AI may draft)* `README.md`: describe the evaluation (what it measures, how to run
  it, that the real run is manual, paid and never in CI) and state **only** the figures of the
  evidence document, each with the date and the sentence that they come from one provider and one
  model and a small synthetic dataset; mark the roadmap row 005 as Done; update the sections the
  intake text said "not measured". Do not add any figure that is not in the evidence document
- [ ] T037 [US6] *(AI may draft)* `docs/ARCHITECTURE.md`: the `evals/` component and its flow
  (dataset to results file to report), the files it reads and writes, and the decisions: grading by
  code with exact comparison and no model as judge, provider failures counted apart, the 10%
  invalid-run rule, the dataset named and fingerprinted, a JSON price table sourced and dated, the
  nearest-rank percentile; update the intake limit that said accuracy is not measured
- [ ] T038 [US6] *(AI may draft)* `CLAUDE.md`: update "Estado actual" and the roadmap table; move to
  "Decisiones ya tomadas" what is confirmed (the two accuracies, the 10% threshold as a script
  parameter, strict "greater than", the definition of unstable and of "right in every run", the
  nearest-rank percentile, the dataset name plus fingerprint and the frozen-after-run rule, JSON
  prices matched by the exact reported model id, no model as judge); add to "Límites conocidos" the
  limits of T035. Keep the Spanish/English split of that file

**Checkpoint**: the numbers in the README are measured, dated and sourced. US6 done

---

## Phase 9: Polish and closing

**Purpose**: Proof, honest documentation, owner review. Documentation claims only what the tests
and the real run prove (constitution VI).

- [ ] T039 Run the full suite and lint: `uv run pytest`, `uv run ruff check .`. Record the number
  of passing tests (read, do not assume; expected: the T001 count plus the new cases of the 5
  functions). Check that `git status` shows no change under `src/`, no `.env`, no key, and that
  `evals/results/` is ignored. Then check SC-009: every accuracy, latency and cost figure in the
  README appears with the same value and the date in `docs/evidence/intake-evals.md`; and SC-010:
  search `evals/`, `docs/evidence/`, `README.md` and `specs/006-intake-evals/` for key-shaped strings
  (for example `sk-` followed by letters or digits, or an `API_KEY=` followed by a real value) and for
  provider error text; none may appear
- [ ] T040 *(owner)* Explanation pass before any commit: explain every new test and every new line
  in your own words, especially why a provider failure is in no denominator, why the threshold is
  "strictly greater than", why the loader checks that the expected values are written in the message,
  why the price is matched by the exact reported model id, and why a content block is a miss and not a
  provider failure. Anything you cannot explain is
  rewritten or removed
- [ ] T041 Only when the owner asks: commit, open the PR to `develop`, wait for CI green, then
  merge. Add the weekly-log entry in the private plan (outside this repo)

---

## Dependencies & Execution Order

- **Phase 1** first. **Phase 2** needs Phase 1 and blocks every story (T005 is used by US2, US3
  and US4).
- **US1** needs Phase 2 (configuration only; it does not use the records). **US2** needs US1 (it
  runs the cases) and T005. **US3** needs US2 (it extends `summarize` and the report). **US4**
  needs US2 (records with usage and latency); it does not need US3 but is placed after it because
  both edit `scoring.py` and `report.py`. **US5** needs US1 to US4 (it checks them). **US6** needs
  US1 to US4 and the owner's real run; T035 to T038 need the figures of T034.
- Within a story: stub, test, see it red, then implementation, then green.
- **Parallel**: T003 with T001 and T002; T004 and T005 (different files). Everything touching
  `scoring.py` or `report.py` is sequential. T036, T037 and T038 touch different files and can be
  drafted together once T035 exists.

### Test count per story

| Story | Tests | Functions |
|---|---|---|
| US1 | 1 | 1 |
| US2 | 2 | 1 |
| US3 | 3, 5 | 2 |
| US4 | 4 | 1 |
| US5 | none (verification of the others) | 0 |
| US6 | none (a real run, manual) | 0 |
| **Total** | | **5** |

Low-risk checks that are **not** tested, kept as a list (plan, "Test plan"): percentile
arithmetic (median, 95th percentile, maximum), the per-category breakdown layout, report wording and
columns, command-line parsing, the append and flush of the results file, skipping cases of other
kinds, the `CI` guard, Windows console encoding, the dataset fingerprint format. T029 and T017
check some of them by hand once.

## Implementation Strategy

- **MVP**: Phase 1, Phase 2, US1 and US2. It already runs every case, grades it and shows two
  accuracies. Do **not** publish a number from it: without US3 a provider failure would pass as a
  wrong answer, and without US3's validity rule a throttled run would look complete.
- **Order of value**: US1 (the dataset) → US2 (accuracy) → US3 (honesty about noise and failures)
  → US4 (latency and cost) → US5 (the guard in CI) → US6 (the real run and the README).
- **The real run (T033, T034) is the last paid step.** Make it only when T039 is green, so a
  throttled or broken run is never mistaken for a result. If the run is invalid, run again later;
  never publish it.
- **Stop rule**: if the week runs short, cut the per-category extras of the report and T037's
  detail first; never cut a test of US1, US2 or US3, and never publish a figure that is not in the
  evidence document.
