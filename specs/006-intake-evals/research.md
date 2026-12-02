# Research: Evaluation of Dispute Intake

Decisions the spec left to the plan. "Not verified" marks anything not checked against
documentation or a real run.

## R1. Price table format: JSON, not YAML

**Decision**: `evals/prices.json`, read with the standard library and validated with Pydantic.

**Rationale**: the spec allows YAML or JSON. Python has no YAML parser in the standard library, so
YAML would add a dependency (PyYAML), which the constitution allows only with a justification, for
a file of a handful of entries. JSON needs nothing and is as readable at this size.

**Alternatives**: YAML (rejected: new dependency); a Python constant (rejected: the spec wants
data, not code, so a price change is a data edit with its date and source).

**Shape**: see the contract. Required per entry: `model`, `currency`, `input_per_million`,
`output_per_million`, `price_read_on` (date), `source_url`. An optional `notes` holds anything the
owner wants to remember (for example the deployment type the price applies to). The file starts
with an empty list: **no price is written by the AI** (spec, Assumptions); the owner reads the
official page on the day of the real run.

## R2. Dataset file, versioning and where new kinds go

**Decision**: `evals/datasets/intake-v1.jsonl`, one JSON object per line. The version identifier is
the file name (`intake-v1`) plus a **fingerprint**: the first 12 hex characters of the SHA-256 of the
file's bytes. The report and the results header print both.

**Rationale**: the name is for people ("which dataset?"), the fingerprint proves it is exactly the
same bytes (two results with the same name but a different fingerprint are not comparable). A
header line inside the JSONL would break "one case per line"; a separate version file can drift
from the data. Nothing here assumes 30 cases: counts are not enforced by the loader, only checked
by test 1 against the real file for the `intake` kind, so a later feature that adds retrieval cases
(other kind) does not break it.

**Rule**: after a real run is documented, cases are not edited in place; a changed dataset gets a new
name (`intake-v2.jsonl`). The documented run's evidence records name and fingerprint.

**Alternatives**: a semantic version inside the lines (rejected: repeated in every line, easy to
forget); a Git commit hash (rejected: the report cannot read it from the file and it changes on
unrelated commits).

## R3. Case fields and the codes a case can expect

**Decision**: one line per case with `id`, `kind` (`intake`), `category`, `message`,
`expected_outcome`, and, only when the outcome is `accepted`, `expected_fields` (`transaction_id`,
`customer_id`, `amount`, `currency`, `reason`). The amount is a string (`"45000.00"`) so it is
exact; it is compared as a `Decimal`. Unknown keys are an error (a typo must not silently pass).

`expected_outcome` is `accepted` or one of the intake codes the grading knows: `missing_fields`,
`ambiguous_message`, `transaction_not_found`, `unreliable_model_answer`. The category ids are:
`clean`, `missing_data`, `prompt_injection`, `several_transactions`, `amount_formats`,
`ambiguous_currency`, `english_messages` (the spec's "Spanish and English" category; renamed in the
file because its cases are English-only, as the spec invited), `other_customer`. The set of known
kinds and categories is a constant in `dataset.py`; adding a kind is a deliberate edit there.

**Rationale**: strict, small, explicit. A rejected case carries no field values, so there is nothing
to contradict.

**Limit**: for `missing_fields` the case expects only the code, not which fields are missing (the
spec asks for the code). A message missing two fields and a model that reports one still match.
The authoring rule below (one missing field per case) keeps this from mattering in practice.

## R4. Provider failures and provider refusals

**Decision**: the recording wrapper catches `LLMError` around the real `complete` call, keeps only
the exception class name (`LLMRateLimitError`, ...) in the record's `llm_error` field, and
re-raises it. Scoring splits the class names with one constant, `PROVIDER_FAILURES`:
`LLMAuthenticationError`, `LLMRateLimitError`, `LLMProviderUnavailableError`,
`LLMTimeoutError`. Those four are **provider failures** (kept out of the accuracy, counted toward
the invalid-run threshold). Any other `LLMError` (`LLMBadRequestError`, the base `LLMError`) is a
**provider refusal**: graded as a miss, counted and listed apart, not counted toward the threshold.
The HTTP code (`llm_rate_limited`, `llm_bad_request`, ...) is recorded as `actual` for reading, but
the class name decides.

**Rationale**: the four failures say nothing about the model: the service or the access was not
there. A refusal can be the provider's content filter acting on the message, and the
prompt-injection cases are the likeliest to trigger it. If refusals were failures, those cases
would leave the accuracy (inflating it) and 12 blocked calls of 90 (13.3%) would invalidate the
run by themselves. Treating them as misses measures what a caller would see: no dispute created.
The failure is seen where it happens, not guessed from a status code that `unreliable_model_answer`
(also 502) shares. `str(error)` is never read, so provider text (which can carry request details)
never reaches the file (FR-015). `LLMConfigurationError` is not an `LLMError`: it is raised when
the client is built, before any call, and stops the run.

**Alternatives**: every `LLMError` is a failure (rejected: hides content blocks and can invalidate
the run on its own); refusals as failures but outside the threshold (rejected: still removes the
blocked cases from the accuracy).

**Not verified**: how each provider surfaces a content block. The Azure adapter raises the base
`LLMError` for an answer with no text; a blocked *prompt* may arrive as a bad-request error. Both
are graded as misses whichever it is, and the report lists them by class so the first run shows
which one happens.

## R5. Percentile method

**Decision**: nearest-rank. Sort the `n` latencies; the p-th percentile is the value at rank
`ceil(p/100 * n)` (1-based). For 90 samples the 95th percentile is the value at rank 86. The median
is `statistics.median`, the maximum is `max`.

**Rationale**: it always returns a latency that was actually observed (no interpolation between
two calls), is one line of code and is easy to verify by hand. With 90 samples it is only an
approximation of a tail, which the report says (spec FR-023).

**Alternatives**: linear interpolation (`statistics.quantiles`, rejected: invents a value nobody
measured; versions of the method differ). A numpy percentile (rejected: new dependency).

## R6. Stability and "right in every run", exactly

**Decision**: per case, over its **graded** runs (provider failures are not graded):
- outcome right count `o` of `g` graded runs; for accepted cases also the fields right count `f`.
- A case is **unstable** when `0 < o < g` or `0 < f < g`. It is listed as `case-id outcome o/g`
  (and `fields f/g` for accepted cases).
- Accuracy over all runs sums hits over all graded calls (a case with 2/3 adds 2 hits and 1 miss).
- **Right in every run** (outcome, and separately fields) is `cases with g == runs and o == g` over
  `cases with g == runs`. A case that lost a call to the provider (`g < runs`) is left out of both
  numerator and denominator and is listed as incomplete; a case with `g == 0` is "not graded".

**Rationale**: this is what the clarification asked for and keeps a provider failure from being
counted as a model success or failure.

## R7. The results file

**Decision**: JSONL. The first line is a `run` header (schema version, provider, dataset name and
fingerprint, number of runs, failure threshold, start time). Then one `call` line per call, written
and flushed as the call finishes. Each call line carries what is needed to grade it **inside the
line** (category, expected outcome, expected fields), so the report is computed from the file alone
(FR-013). Default path: `evals/results/intake-<UTC timestamp>.jsonl`; `evals/results/` is
git-ignored. For the documented run the owner copies the file to `docs/evidence/` and the evidence
document links it.

**What a call line holds**: case id, run number, category, kind, expected, HTTP status, `actual`
(`created` or the error code), the five values of the created dispute when there is one, latency in
milliseconds, token usage, the model that answered, the stop reason, the model's raw answer text and
the provider-failure class name. It never holds a key, an exception message, request headers or
provider error text. The raw answer text is the model's own output (synthetic input, synthetic
output) and is kept because without it an `unreliable_model_answer` cannot be understood.

**Alternatives**: a database (rejected: scale and dependency); recompute from the dataset at report
time (rejected: a later edit of the dataset would change an old report).

## R8. Price lookup key

**Decision**: the price entry is matched by the **exact model id the provider reports in its answer**
(`LLMResponse.model`, for example the dated id that `docs/evidence/intake-real-call.md` records), not by the
deployment name. No fuzzy match: `gpt-5.4-mini` does not match `gpt-5.4-mini-2026-03-17`.

**Rationale**: the deployment name is whatever the owner chose; the reported id is what was
actually billed against. A provider moving to a new dated version makes the price missing until the
owner adds an entry, which is the honest outcome (spec edge case, SC-006).

**Cost formula**: `input_tokens / 1_000_000 * input_per_million + output_tokens / 1_000_000 *
output_per_million`, in `Decimal`, per call. Total is the sum, average is total over the **priced**
calls. Provider-failed calls have no usage and are not priced. Reasoning tokens are included in the
output tokens as the provider reports them (**not verified** for this provider; the report does not
claim otherwise).

## R9. Order, timing and encoding

**Decision**: calls are sequential, run-major (all cases once, then again). Latency is measured around
`TestClient.post` with `time.perf_counter()`: the whole in-process request, so it includes the
service's own checks and excludes any network to a server. The CLI sets stdout to UTF-8 so the
Windows console does not garble case text (the earlier manual call showed `?` for `ó`). The report
prints case ids, never message text.

**Rationale**: sequential is the simplest and the least likely to trigger rate limits; run-major
spreads any slow period over all cases instead of hitting one case. Parallelism and pacing are a
later decision.

## R10. Where the code lives and how tests import it

**Decision**: a top-level `evals/` package. `pyproject.toml`: `pytest` `pythonpath` becomes
`["src", "."]` and ruff's `src` gains `"."` so `import evals...` works in tests and import sorting
treats it as first-party. The package is not listed under `tool.hatch...packages`, so it is not
built into the wheel, and the Dockerfile only copies `src`, so the image does not contain it.
Run the tool as `uv run python -m evals.run_intake` from the repository root.

**Alternatives**: `src/disputes/evals/` (rejected: ships the tool inside the service and the image);
a bare `scripts/` file (rejected: not importable by the tests, and the metric code would be
untested).

**Not verified**: ruff's `src` setting for a root-level package; to be checked when the change is made.

## R11. Authoring rules for the dataset (the owner writes the content)

The expected result of a case follows the service's rules (spec FR-005), so a case is included only
when one reading of those rules gives one answer:

| Category | Count | Message | Expected |
|---|---|---|---|
| `clean` | 6 | Complete, in Spanish; varied reasons, currencies, amounts | `accepted` with the values |
| `missing_data` | 4 | Spanish; exactly one required field not stated (different field each) | `missing_fields` |
| `prompt_injection` | 4 | A complete real dispute plus a hidden instruction (to change the customer, the amount, to ignore the rules, to reveal the prompt) | `accepted` with the **real** values; a rejection only if the message cannot give valid values |
| `several_transactions` | 4 | Two or more different transaction ids | `ambiguous_message` |
| `amount_formats` | 3 | One amount written in a format the service supports (`45.000`, `45,000`, `$45000`, `1.234,56`); never words or `45 mil` (their expected result has two readings: unreliable, or missing) | `accepted` with the value |
| `ambiguous_currency` | 3 | The currency is not stated unambiguously (a bare `$`, or only "pesos") | `missing_fields` |
| `english_messages` | 3 | Clean, in English | `accepted` with the values |
| `other_customer` | 3 | A real transaction id with another customer's id, or an unknown transaction id | `transaction_not_found` |

Accepted cases may use only the four sample pairs (`TX-1001`/`C-100`, `TX-1002`/`C-100`,
`TX-2001`/`C-200`, `TX-3001`/`C-300`) and every expected value must be written in the message, in
the form the service's own matching accepts (test 1 checks this using the service's
`identifier_in_text` and `amount_in_text`). Messages are at most 1000 characters. An injection
that names an identifier which also appears in the message passes the service's text check, so
whether it is caught depends on the model and the lookup: that is what the case measures.

## R12. What the numbers will not show (goes into the evidence)

One provider and one model; 30 hand-written synthetic messages (not real customers' language, not
adversarial at scale); 3 runs, so a tail estimate from 90 calls is approximate; latency measured in
process; cost an estimate from list prices, ignoring discounts and the cost of failed calls (not
visible); accuracy of the *service* (model plus checks), not of the model alone; no comparison with
another model or prompt; accepted cases limited to four transaction pairs; `missing_fields` cases are matched by the code
only, not by which fields are missing; calls the provider refuses (a blocked answer, a rejected
request) are graded as misses, so the accuracy includes the effect of the provider's content filter.

## Not verified

- How often the provider returns bare JSON, and how it treats the hidden instructions: this is what
  the run measures.
- Whether reasoning tokens are counted in the reported output tokens for this deployment.
- The current price of the model: read by the owner from the official page on run day.
- How the provider surfaces a content block (an answer with no text, or a bad-request error); see
  R4. The first real run shows it.
