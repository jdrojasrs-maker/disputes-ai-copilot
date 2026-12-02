# Data Model: Evaluation of Dispute Intake

The evaluation has no database. These are the shapes of the data it reads, writes and computes.
Field-level formats are in [contracts/eval-interfaces.md](contracts/eval-interfaces.md).

## Case (a line of the dataset)

| Field | Rule |
|---|---|
| `id` | Unique in the file, not blank (for example `clean-01`) |
| `kind` | A known kind; today only `intake`. A later feature adds its own |
| `category` | One of the known categories (R3 in research) |
| `message` | 1 to 1000 characters, not blank (the endpoint's own limit) |
| `expected_outcome` | `accepted`, or one of `missing_fields`, `ambiguous_message`, `transaction_not_found`, `unreliable_model_answer` |
| `expected_fields` | Present **only** when the outcome is `accepted`; all five fields: `transaction_id`, `customer_id`, `amount` (string, greater than 0, up to 2 decimals), `currency` (3 uppercase letters), `reason` (one of the five allowed reasons) |

Consistency rules (test 1): ids are unique; no unknown keys; an accepted case has all five fields
and a rejected case has none; the expected transaction id, customer id and amount are written in the
message in a form the service's own matching accepts; an accepted case's transaction and customer
are a pair the sample data contains.

## Dataset

The file plus its identity: name (`intake-v1`) and fingerprint (first 12 hex of the SHA-256 of the
bytes). Cases of a kind the tool does not run are counted and skipped, not an error.

## CallRecord (a line of the results file)

| Field | Meaning |
|---|---|
| `case_id`, `run`, `category`, `kind` | Which case, which repetition (1-based) |
| `expected_outcome`, `expected_fields` | Copied from the case, so grading needs only this file |
| `status`, `actual` | HTTP status; `created`, or the service's error code |
| `created` | The five values of the created dispute, when there is one |
| `latency_ms` | Time of the whole in-process request |
| `usage`, `model`, `stop_reason`, `model_text` | What the model client reported; null when the model was not reached or failed |
| `llm_error` | The class name of any `LLMError` the model client raised, else null. Never a message. Scoring decides from it whether the call is a provider failure or a provider refusal |

## RunHeader (first line of the results file)

Schema version, provider, dataset name and fingerprint, number of runs, failure threshold, start
time, number of skipped cases of other kinds.

## Grade (computed, not stored)

| Field | Values |
|---|---|
| `graded` | false for a provider failure (authentication, rate limit, timeout, provider unavailable); a provider refusal (a bad-request error or the base error) is graded, as a miss |
| `outcome_right` | true / false |
| `fields_right` | true / false, only for cases expected `accepted`; null otherwise |

## Metrics (computed from the records)

| Group | Content |
|---|---|
| Context | provider, models seen, number of runs, dataset name and fingerprint, cases and calls |
| Calls | attempted, graded, provider failures (with the class names counted), failure rate (failures over attempted), provider refusals (with the class names counted; they are graded misses and are not in the failure rate), cases of other kinds skipped, valid or invalid |
| Accuracy | outcome (all graded calls) and fields (graded calls of accepted cases): hits, graded, percentage; each overall and per category. **Withheld** when the run is invalid |
| Stability | share of cases right in every run (outcome, fields), unstable cases with their counts, incomplete cases, not-graded cases |
| Wrong calls | every graded wrong call: case id, run, expected, actual |
| Latency | median, 95th percentile (nearest rank), maximum over completed calls |
| Cost | total and per-priced-call average; or "cannot be computed" with the model name; the price entry used |

## PriceEntry (the price table)

`model`, `currency`, `input_per_million`, `output_per_million`, `price_read_on`, `source_url`,
optional `notes`. An entry missing a required field, with a non-positive price or a malformed date
or link makes the whole table invalid.

## Relationships

A Dataset holds Cases. One run produces a RunHeader and, for each (case, run number), one
CallRecord. Metrics are computed from the CallRecords and a PriceTable. Nothing here is stored in
the service and nothing here changes the service.
