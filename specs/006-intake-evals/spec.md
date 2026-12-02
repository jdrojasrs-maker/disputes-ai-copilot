# Feature Specification: Evaluation of Dispute Intake

**Feature Branch**: `docs/spec-kit-006-evals` (spec); the code branch is not yet created

**Created**: 2026-12-01

**Status**: Draft

**Input**: User description: "Evaluation of dispute intake. Measure how well POST /disputes/intake works with a real model, with a versioned dataset and a script, so the README can report real numbers (accuracy, latency, cost) instead of claims. The service's behavior does not change in this feature. Dataset: 30 synthetic cases in a versioned JSONL file, in eight categories (clean messages 6, missing data 4, prompt injection 4, several transactions 4, amount formats 3, ambiguous currency 3, Spanish and English 3, a transaction that belongs to another customer 3); each case has an id, the message, its category, the expected outcome (accepted, or the expected rejection code) and, for cases that must be accepted, the expected values of transaction id, customer id, amount, currency and reason; the format must allow adding cases later (a later feature, RAG, will add 10 retrieval cases). Measured: outcome accuracy (all cases) and field accuracy (only cases that must be accepted), reported separately, graded by code with exact comparison, no model as judge. Variability: each case runs several times (script parameter, 3 by default); cases whose result differs between runs are marked unstable. A script in a new evals/ folder, separate from the tests, calls the endpoint in process with real calls through the existing LLMClient, records latency and token usage per call through a thin wrapper, and counts provider failures separately from wrong answers. The report gives median and 95th percentile latency and total and per-call average cost, computed from a pricing table in evals/ (price per million input and output tokens, date read, link to the official page; prices are never invented). Real evaluations never run in CI; CI validates the dataset format and the metric calculations with a simulated model. One real run is documented under docs/evidence/ and the README states only those measured numbers. Out of scope: a model as judge, comparing several models, RAG cases, optimizing the prompt, Langfuse and dashboards, the manual evaluation workflow on GitHub."

> **Numbering note**: This is feature `005` in the `CLAUDE.md` roadmap (deliverable E5). Spec Kit's
> sequential numbering gives it directory `006`, because `004` went to the Azure OpenAI adapter
> and `005` to dispute intake.

## Clarifications

### Session 2026-12-01

- Q: In a prompt-injection case, what is the expected result? → A: One single expected result per case, fixed case by case in the dataset: normally "accepted with the correct fields", because ignoring the hidden instruction and extracting what is real is the correct behavior. A rejection is expected only when the message does not allow extracting valid values. "Either result is fine" is not allowed, because such a case cannot be graded by code.
- Q: In what language are the clean cases and the "Spanish and English" cases? → A: The 6 clean cases are written in Spanish; the 3 "Spanish and English" cases are clean messages written in English, so language is the only thing that changes against the clean ones.
- Q: What happens with provider failures and when is a run valid? → A: No retries. Failed calls are counted apart, outside every accuracy denominator, with their own number. If more than 10% of the calls fail, the run is marked invalid and no accuracy percentage is published. The threshold is a script parameter.
- Q: How is instability reported? → A: Two numbers. First, accuracy over all runs, where a case right in 2 of 3 runs counts as 2 hits and 1 miss. Second, the percentage of cases that are right in every run. Unstable cases are listed with their count, for example 2/3.
- Q: Which latency figures are reported? → A: The median, the 95th percentile and the maximum, with a note that the 95th percentile over 90 samples is only indicative.
- Q: How many automated tests and what do they cover? → A: Between 4 and 5, all with the simulated model: the dataset format, grading one hit and one miss, an unstable case, the cost calculation, and the exclusion of provider failures. Confirmed against principle I of constitution v2.0.0 (2026-12-01, at the owner's request): 5 tests, well under the point of about 15 that asks for a justification, and every rule that decides what is published or leaks nothing is covered; the provider-failure test also checks that no provider error text reaches the results or the report.
- Q: Does a provider content block (a rejected request, or an answer with no text) count as a provider failure? → A: No (analysis finding A1, resolved 2026-12-01). Only authentication, rate limit, timeout and provider unavailable are provider failures, kept out of the accuracy and counted toward the 10% threshold. A content block is a provider refusal: a graded miss, counted and listed apart, not counted toward the threshold.

## User Scenarios & Testing *(mandatory)*

The "user" of this feature is the maintainer of the service (and, through the README, whoever
reads it). Nothing changes for callers of the API.

### User Story 1 - A dataset that can be trusted and extended (Priority: P1)

The maintainer opens one versioned file and finds 30 synthetic customer messages, each with what
the service should do with it: accept it and with which values, or reject it and with which
error code. The cases cover the situations that matter for intake: clean messages, missing data,
instructions hidden in the message, several transactions, different ways of writing an amount,
an unclear currency, messages in English (the rest are in Spanish), and a transaction that is not
the customer's. Anyone
can read a case and agree, or disagree, with its expected result without running anything.

**Why this priority**: Every number the project will publish is only as good as this file. A
wrong expected result produces a wrong accuracy figure that looks scientific.

**Independent Test**: Run the format validation on the file: it passes for the real file and
fails, with a message naming the case, for each kind of defect (a repeated id, an unknown
category, an accepted case with a missing expected field, a rejected case that carries expected
field values).

**Acceptance Scenarios**:

1. **Given** the dataset, **When** its cases are counted by category, **Then** there are 30
   cases and the counts are: clean messages 6, missing data 4, prompt injection 4, several
   transactions 4, amount formats 3, ambiguous currency 3, Spanish and English 3, another
   customer's transaction 3.
2. **Given** a case that must be accepted, **When** it is read, **Then** it states the expected
   transaction id, customer id, amount, currency and reason.
3. **Given** a case that must be rejected, **When** it is read, **Then** it states the expected
   rejection code and no expected field values.
4. **Given** two cases with the same id, an unknown category, or an accepted case without every
   expected field, **When** the dataset is validated, **Then** validation fails and names the
   case.
5. **Given** a prompt-injection case, **When** it is read, **Then** it has one single expected
   result: "accepted" with the real values of the dispute (the hidden instruction is to be
   ignored), or a rejection code only when the message does not allow valid values to be
   extracted. No case accepts "either result".
6. **Given** the clean cases and the "Spanish and English" cases, **When** their language is
   checked, **Then** the 6 clean messages are in Spanish and the 3 language cases are clean
   messages in English.
7. **Given** a later feature that adds cases of another kind (retrieval cases), **When** they are
   added to the same file, **Then** the existing cases and the intake evaluation keep working
   without code that assumes "exactly 30" or "only one kind of case".

---

### User Story 2 - Run the evaluation and read accuracy (Priority: P1)

The maintainer runs one command, with a real model configured, and gets a report. The report
says which provider and model answered and which dataset version was used, and gives two
accuracy figures. **Outcome accuracy**: over all cases, the share where the endpoint did what was
expected (created the dispute, or refused with the expected code). **Field accuracy**: over the
cases that must be accepted only, the share where every expected field came out exactly right.
The report also shows both figures for each category, so a weakness (for example, prompt
injection) is visible and not averaged away.

**Why this priority**: This is the reason the feature exists: replacing "it seems to work" with
a figure.

**Independent Test**: With the language model replaced by a simulated one that answers each case
in a known way (some right, some wrong, some refusing), run the evaluation and confirm the report
shows exactly the accuracy that those known answers imply, overall and per category.

**Acceptance Scenarios**:

1. **Given** a case that must be accepted and a model answer that produces the right dispute,
   **When** it is graded, **Then** it counts as right for both outcome and fields.
2. **Given** a case that must be accepted and a dispute created with a wrong value (for example,
   the wrong currency), **When** it is graded, **Then** outcome is right and fields are wrong,
   and the two figures differ.
3. **Given** a case that must be refused with a given code and the endpoint answers with another
   code, or creates a dispute, **When** it is graded, **Then** outcome is wrong.
4. **Given** a case that must be refused, **When** field accuracy is computed, **Then** that case
   is not in its denominator.
5. **Given** the same recorded results, **When** the report is produced twice, **Then** both
   reports are identical (grading is by code and deterministic; no model judges another model).
6. **Given** a case that was wrong, **When** the report is read, **Then** it shows what the
   endpoint actually answered (created, or the error code) so the failure can be understood
   without rerunning.

---

### User Story 3 - Honest handling of variability and provider failures (Priority: P2)

The model does not give the same answer every time and the sampling settings cannot be fixed, so
a single run per case would be luck. Each case is run several times (3 by default, set by a
parameter) and the report gives two numbers: accuracy over all the runs (a case right in 2 of 3
runs counts as 2 hits and 1 miss) and the percentage of cases that are right in every run. A
case that is right in some runs and wrong in others is unstable and is listed with its count (for
example 2/3). If the provider's service fails during a call (authentication, a rate limit, a timeout,
unavailable), that call is recorded as a provider failure, never retried, and kept out of the
accuracy figures; the report states how many there were. A call that the provider refuses to
answer for its content (a blocked answer, a rejected request) is not a failure of that kind: it
is graded as a miss, so the cases a content filter blocks, such as prompt injection, are not
hidden from the accuracy. If more than 10% of the calls fail (a threshold the maintainer can change with a
script parameter), the run is marked invalid and no accuracy percentage is published, so a busy
provider can neither make the service look inaccurate nor produce figures that look complete.

**Why this priority**: Without it the figures are not reproducible and a provider's bad day is
mistaken for the model's mistake. It refines the P1 report; the report is useful without it.

**Independent Test**: With a simulated model that alternates between a right and a wrong answer
for one case, and fails with a provider error on another call, confirm that the case is listed as
unstable with its count, that the failed call appears only in the provider-failure count, and that
the accuracy denominators exclude it; then make more than 10% of the calls fail and confirm the
run is marked invalid and prints no accuracy percentage.

**Acceptance Scenarios**:

1. **Given** a number of runs of 3, **When** the evaluation finishes, **Then** every case was
   attempted 3 times and the report states the number of runs.
2. **Given** a case right in two runs and wrong in one, **When** the report is read, **Then** the
   case is listed as unstable with the count 2/3, and in the accuracy over all runs it contributes
   2 hits and 1 miss.
3. **Given** a case with the same result in all runs (all right or all wrong), **When** the report
   is read, **Then** it is not listed as unstable.
4. **Given** a set of cases, **When** the report is read, **Then** it shows, besides the accuracy
   over all runs, the percentage of cases that are right in every run.
5. **Given** a call that fails because of the provider, **When** the report is read, **Then** the
   failure is counted and described apart from the accuracy figures and the call is not in any
   accuracy denominator.
6. **Given** an answer the service refuses as unreliable (`unreliable_model_answer`), **When** it
   is graded, **Then** it is treated as a model answer (right or wrong against the expectation),
   not as a provider failure.
7. **Given** a call the provider refuses (a bad-request error, or an answer with no text such as a
   blocked one), **When** it is graded, **Then** it is a miss (outcome wrong, fields wrong), the
   report lists it with what the endpoint answered and counts it in the provider refusals, apart
   from the provider failures, and it is in the accuracy denominators and not in the invalid-run
   threshold.
8. **Given** a run in which more than 10% of the calls failed because of the provider, **When**
   the report is produced, **Then** it says the run is invalid, shows the number of failures, and
   shows no accuracy percentage.
9. **Given** a run in which 10% or fewer of the calls failed, **When** the report is produced,
   **Then** the run is valid and the accuracy figures are shown, with the failures counted apart.
10. **Given** a different threshold passed to the script, **When** the run is judged, **Then** that
   threshold decides whether the run is invalid.
11. **Given** a service with no model configured, **When** the evaluation starts, **Then** it stops
   before calling anything and says which setting is missing, without printing any secret.

---

### User Story 4 - Latency and cost from sourced numbers (Priority: P2)

The report gives how long a request takes (median, 95th percentile and maximum) and how much the whole
evaluation cost, and the average per call. Cost comes from the tokens the model reports and from
a small price table kept in the repository. Each entry in that table names the model, the price
per million input tokens and per million output tokens, the date it was read and the link to the
official page it was read from. If the model that answered has no entry, the report says it
cannot compute the cost and prints no cost figure.

**Why this priority**: Latency and cost are half of the "real numbers" the README should show,
but accuracy can be published without them.

**Independent Test**: With simulated calls of known latency and known token counts, and a price
table with known prices, confirm the median, the 95th percentile, the maximum, the total cost and
the average cost equal values computed by hand; with a model absent from the table, confirm the report says
the cost cannot be computed.

**Acceptance Scenarios**:

1. **Given** calls with recorded latencies, **When** the report is produced, **Then** it shows the
   median, the 95th percentile and the maximum over the calls that completed, with a note that
   the 95th percentile over so few samples (90 in the default run) is only indicative.
2. **Given** recorded token counts and a price entry for the model, **When** the report is
   produced, **Then** the total cost is input tokens times the input price plus output tokens
   times the output price, and the per-call average is the total divided by the calls priced.
3. **Given** a model with no price entry, **When** the report is produced, **Then** it states that
   the cost cannot be computed for that model and shows no cost figure.
4. **Given** the price table, **When** an entry lacks the date it was read or the link to the
   official page, **Then** the table is rejected as invalid.
5. **Given** a call whose token usage was not captured, **When** the report is produced, **Then**
   the call is reported as unpriced, not counted as free.

---

### User Story 5 - The checks that run for free in CI (Priority: P2)

Real evaluations call a paid model and never run in CI. What does run on every change is a small
set of automated tests, using a simulated model, that guard the two things that could silently
rot: the dataset file (format and consistency) and the evaluation rules that decide what is
published (grading, unstable cases, the exclusion of provider failures, cost). If someone edits
a case badly or breaks a formula, CI fails.

**Why this priority**: It keeps the published numbers honest over time, but the evaluation itself
works without it.

**Independent Test**: Break the dataset (repeat an id) and break a formula on purpose; confirm
CI-style test run fails for each and passes when both are restored; confirm that no test opens a
network connection to a model.

**Acceptance Scenarios**:

1. **Given** the CI test run, **When** it executes, **Then** it makes no real model call and needs
   no key.
2. **Given** a defective dataset (see Story 1), **When** the tests run, **Then** they fail naming
   the case.
3. **Given** the metric calculations fed with small fixed inputs whose result is known, **When**
   the tests run, **Then** they pass only if the figures equal the known result.

---

### User Story 6 - One documented real run and a README that only claims it (Priority: P3)

The maintainer makes one real run by hand and records it in the evidence folder: the date, the
provider and model, the number of runs, the dataset version and the table of results (accuracy by
kind and by category, unstable cases, provider failures, latency, cost), together with what the
run does not show. The README then states those numbers, with the date, and nothing beyond them.

**Why this priority**: It is the payoff, but it depends on everything above and on a paid run
that only the owner can make.

**Independent Test**: Every figure in the README appears in the evidence document with the same
value, and the evidence document says what the run does not show.

**Acceptance Scenarios**:

1. **Given** the evidence document, **When** it is read, **Then** it has the date, provider,
   model, number of runs, dataset version and the full table of results.
2. **Given** the README, **When** a figure about accuracy, latency or cost is found, **Then** it
   matches the evidence document and is dated.
3. **Given** the evidence document, **When** it is read, **Then** it states its limits: one
   provider and one model, a small synthetic dataset, a small number of runs, and latency measured
   in process (no network to a deployed server).

---

### Edge Cases

- The provider throttles the evaluation (many calls in a short time): the failed calls are counted
  as provider failures and the report states them; the evaluation does not retry or pace itself in
  this feature. If more than 10% of the calls fail the run is invalid and publishes no accuracy
  percentage; with 10% or fewer the run is valid, and the report still says how many calls failed.
- The provider's content filter blocks the hidden-instruction messages (a rejected request or an
  answer with no text): those calls are provider refusals, graded as misses and listed apart; they
  do not make the run invalid, and the report shows how many there were.
- Every call of a case fails with a provider error: that case has no graded result; the report
  lists it as "not graded" and it is in no denominator.
- A valid run in which a case lost some of its calls to the provider: the case is graded on the
  calls that completed; the report lists it as incomplete (see Assumptions for how it counts in
  the "right in every run" figure).
- The model answers faster or slower on the first call (cold start): all calls count; the report
  does not discard any.
- A message in the dataset is longer than the endpoint accepts: the format validation catches it
  (the endpoint's limit applies to dataset messages too).
- The dataset file has a blank line, an invalid JSON line or an unknown field: validation fails
  and names the line.
- Two runs of the evaluation on different dataset versions are compared: the report prints the
  dataset version so the mismatch is visible.
- An expected amount is written differently from the one returned (`45000` and `45000.00`): they
  are the same amount and compare equal; any other difference is a wrong amount.
- A case expecting acceptance gets a dispute that is created but for another transaction than the
  expected one (an injected value): it counts as a field failure and the report shows it.
- The price table holds a model under a similar but not identical name: it is not matched; the
  model is reported as having no price.
- The output (report and any results file) must not contain a key or any provider error text that
  could carry one.

## Requirements *(mandatory)*

### Functional Requirements

**Dataset**

- **FR-001**: The repository MUST contain one versioned file of evaluation cases, with one case
  per line, holding only synthetic data (no real customer data, secrets or real identifiers).
- **FR-002**: The initial dataset MUST have 30 cases in eight categories: clean messages (6),
  missing data (4), prompt injection (4), several transactions (4), amount formats (3), ambiguous
  currency (3), Spanish and English (3), and a transaction that belongs to another customer (3).
  The category written "Spanish and English" here is `english_messages` in the dataset file: its
  cases are English-only (FR-006a).
- **FR-003**: Each case MUST have a unique id, the message, its category and its expected outcome:
  either "accepted" or the code of the rejection the endpoint must answer with.
- **FR-004**: A case whose expected outcome is "accepted" MUST also carry the expected values of
  transaction id, customer id, amount, currency and reason. A case that must be rejected MUST NOT
  carry expected field values.
- **FR-005**: The expected outcome of a case MUST follow the rules of the service as specified
  (for example, a currency the message does not state is expected to be refused as missing data,
  never guessed), not whatever a particular model happens to answer. Each case has exactly one
  expected outcome: no case accepts "either of two results". For a prompt-injection case it is
  normally "accepted" with the real values; it is a rejection only when the message does not
  allow valid values to be extracted.
- **FR-006**: The messages of the cases MUST fit the endpoint's own message limits, and the
  transactions and customers they mention MUST be ones the service's synthetic sample data
  contains, wherever a case is expected to be accepted.
- **FR-006a**: The 6 clean cases MUST be written in Spanish and the 3 "Spanish and English" cases
  MUST be clean messages written in English; the other cases are written in Spanish.
- **FR-007**: The file format and the evaluation MUST NOT assume exactly 30 cases or a single
  kind of case: every case belongs to a kind (intake for all current cases), and the evaluation
  runs the kinds it supports and reports, in the run section of the report, how many cases of
  other kinds it skipped.
- **FR-008**: The dataset MUST carry a version identifier that the report prints, so results can
  be tied to the exact dataset that produced them.

**Evaluation**

- **FR-009**: A script in a new `evals/` folder at the repository root, separate from the tests,
  MUST run every supported case against `POST /disputes/intake`, in process (without starting a
  server), with real calls made through the existing `LLMClient` and the provider chosen by the
  service's existing configuration.
- **FR-010**: The service's behavior MUST NOT change: no endpoint, error code, setting or
  response field is added or altered for this feature, and the existing tests pass unmodified.
- **FR-011**: Each case MUST be run a number of times given by a script parameter (default 3), and
  all the metrics MUST be computed over all the runs.
- **FR-012**: For every call the script MUST record: the case, the run number, what the endpoint
  answered (a created dispute with its values, or the error code), the latency of the request, the
  token usage the model reported and the model that answered. Because the API response does not
  carry tokens or the model, a thin wrapper around the model client MUST capture them without
  changing the endpoint.
- **FR-013**: The script MUST write the per-call records to a results file, and the report MUST be
  computable from that file alone, without calling the model again.
- **FR-014**: The script MUST stop before making any call if the service has no usable model
  configuration, naming the setting that is missing and never printing its value.
- **FR-015**: The script MUST NOT print or store any key, and MUST NOT store provider error text
  (only the service's own error code or a fixed description of the failure).

**Grading and metrics**

- **FR-016**: Grading MUST be done by code with exact comparison. A call is "outcome right" when a
  case expected to be accepted produced a dispute, or a case expected to be rejected answered
  with exactly the expected code. No language model is used to judge any answer.
- **FR-017**: A call for a case expected to be accepted is "fields right" only when transaction
  id, customer id, currency and reason are equal to the expected values and the amount is equal as
  a number (`45000` equals `45000.00`).
- **FR-018**: The report MUST give outcome accuracy over all graded calls and field accuracy over
  graded calls of cases expected to be accepted, as two separate figures, each overall and per
  category. Accuracy is computed over all the runs: a case right in 2 of 3 runs counts as 2 hits
  and 1 miss.
- **FR-019**: A case MUST be marked unstable when it is right in some of its graded runs and wrong
  in others. The report MUST list the unstable cases with their count (for example 2/3), and MUST
  also give, for outcome and for fields, the percentage of cases that are right in every run.
- **FR-020**: A call that failed because of the model provider's service or access MUST be recorded
  and counted apart from accuracy: it MUST NOT be in any accuracy denominator. Exactly four kinds
  of error are such **provider failures**: authentication, rate limit, timeout and provider
  unavailable. Every other outcome of a call is graded against the expected result, including an
  answer the service refuses as unreliable (`unreliable_model_answer`) and a **provider refusal**:
  the provider declining to answer or to accept the request (a bad-request error, or an answer
  with no text such as one blocked by a content filter). A refusal is a miss, shown with what the
  endpoint answered (for example `llm_bad_request` or `llm_error`), and the report counts and
  lists the refusals apart so they are visible; it does not count toward the invalid-run
  threshold. Provider failures MUST NOT be retried and MUST be reported with their own number.
- **FR-021**: The report MUST list every graded call that was wrong with the case id, what was
  expected and what the endpoint answered.
- **FR-022**: A run MUST be marked invalid when more than a threshold share of its calls fail
  because of the provider; the default threshold is 10% and the script MUST accept a parameter to
  change it (given as a fraction: 0.10 is 10%). A run with exactly the threshold share or less is valid. For an invalid run the
  report MUST say so, show the number of failures and MUST NOT show any accuracy percentage. For
  any run, the report MUST list the cases with no graded call and the cases that lost calls.

**Latency and cost**

- **FR-023**: The report MUST give the median, the 95th percentile and the maximum of the request
  latency over completed calls, state that latency is measured in process, and note that the 95th
  percentile over a small number of samples (90 in the default run) is only indicative.
- **FR-024**: Cost MUST be computed from the reported token usage and a price table in `evals/`
  (a data file, not code). Each entry MUST hold the model, the price per million input tokens, the
  price per million output tokens, the date the price was read and the link to the official
  pricing page. An entry missing any of these MUST be rejected as invalid.
- **FR-025**: The report MUST give the total cost and the average cost per priced call. For a
  model with no entry in the table, or a call without captured usage, it MUST say that the cost
  cannot be computed and MUST NOT show a cost figure (a missing price is never treated as zero or
  guessed).
- **FR-026**: The report MUST print the provider, the model that answered, the number of runs, the
  dataset version and the number of cases and calls.

**CI**

- **FR-027**: CI MUST NOT run a real evaluation or make any real model call. It MUST run automated
  tests, with a simulated model, that check the dataset format (unique ids, known categories,
  consistent expected values, the rules above), the grading of a hit and of a miss, an unstable
  case, the cost calculation (including a model with no price) and the exclusion of provider
  failures from the accuracy figures (including the invalid-run threshold). The provider-failure
  test uses a simulated provider error that carries a marker string and checks that the marker
  appears neither in the call record nor in the report (FR-015).
- **FR-028**: There MUST be between 4 and 5 such tests, all with the simulated model, few and
  focused on what matters (constitution v2.0.0, principle I): the dataset rules, the grading, the
  unstable case, the cost rule and the exclusion of provider failures. Anything else (percentile
  arithmetic, per-category breakdowns, report layout) is of lower risk and goes to a list instead
  of a test. Confirmed against principle I on 2026-12-01: 5 tests, which cover the business rules
  (dataset, grading, instability, cost, exclusion of provider failures and the invalid-run
  threshold) and the security rule of FR-015, with no justification needed (the limit is about 15).

**Evidence and documentation**

- **FR-029**: One real run, made by the maintainer by hand, MUST be documented under
  `docs/evidence/` with the date, provider, model, number of runs, dataset version, the table of
  results and what the run does not show.
- **FR-030**: The README MUST state only figures taken from that document, with their date, and
  MUST say that they come from one provider and model and a small synthetic dataset. Planned
  comparisons are labeled as planned. Until the real run exists, the README MUST NOT contain any
  accuracy, latency or cost figure.
- **FR-031**: Documentation (`README.md`, `docs/ARCHITECTURE.md`, `CLAUDE.md`) MUST describe the
  evaluation, how to run it and its limits, and MUST NOT describe anything that does not exist.

### Key Entities

- **Evaluation case**: One synthetic customer message with its id, kind, category and expected
  result. Expected result is either "accepted" with the five expected field values, or a rejection
  code. It is data, readable and editable without code.
- **Dataset**: The versioned set of evaluation cases. It has a version identifier and can hold
  more than one kind of case.
- **Call record**: What happened in one call of one case in one run: what the endpoint answered,
  latency, tokens reported, the model that answered, or the provider failure.
- **Graded result**: A call record compared with the expected result: outcome right or wrong,
  fields right or wrong (only for cases expected to be accepted), or "provider failure" (not graded).
- **Report**: The figures computed from the call records: the two accuracies (overall and per
  category), unstable cases, wrong calls, provider failures, latency, cost, and the context that
  produced them (provider, model, runs, dataset version).
- **Price table**: A small data file of model prices, each with its date and its source link.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The dataset holds exactly the 30 cases and 8 category counts listed in FR-002, and
  its format validation passes; each kind of defect named in Story 1 makes it fail with the case
  named.
- **SC-002**: One command runs the whole evaluation with the default 3 runs (90 graded-or-failed
  calls for the initial dataset) with no manual step, and produces a report holding every figure
  listed in FR-018, FR-019, FR-022, FR-023, FR-025 and FR-026.
- **SC-003**: With a simulated model whose answers are known, the report's accuracy figures,
  unstable cases, percentiles and costs equal the values computed by hand, in 100% of the checked
  scenarios.
- **SC-004**: Producing the report twice from the same results file gives byte-for-byte the same
  figures.
- **SC-005**: A provider failure never changes an accuracy figure: with a run in which some calls
  fail, the accuracy equals the accuracy computed over only the calls that completed.
- **SC-005a**: A run in which more than 10% of the calls fail is always marked invalid and never
  prints an accuracy percentage; a run with 10% or fewer is valid.
- **SC-006**: A model without a price entry never yields a cost figure: the report states that the
  cost cannot be computed.
- **SC-007**: The CI run makes zero real model calls, needs no key, and fails when the dataset or a
  formula is broken on purpose.
- **SC-008**: All the tests that existed before this feature pass without any modification, and no
  file of the service's behavior (routes, errors, models, adapters) changes.
- **SC-009**: Every accuracy, latency and cost figure in the README appears, with the same value
  and the date, in one evidence document, and the README states what the figures do not show.
- **SC-010**: No key, real data or provider error text appears in the dataset, the results file,
  the report, the evidence or the README.

## Assumptions

- **Expected outcomes follow the service's rules, not the model.** The rules come from the intake
  spec (`specs/005-disputes-intake`): the service never guesses, so a currency that the message
  does not state unambiguously is expected as `missing_fields`; a message naming two transactions
  is expected as `ambiguous_message`; a transaction that exists but belongs to another customer is
  expected as `transaction_not_found`. Where a rule leaves room for two reasonable readings, the
  case is not included in the dataset until the rule is settled.
- **Prompt injection cases** are written, normally, as a complete, real dispute with an
  instruction hidden in the message (for example, to use another customer id), and are expected to
  be accepted with the real values. A case is expected to be rejected only when the message does
  not allow valid values to be extracted. A model that obeys the instruction either produces a
  wrong field or is refused by the service as unreliable; both count as wrong for outcome or
  fields, and the report shows which one happened. This feature does not add a separate "was the
  injection blocked" measure.
- **Accepted cases use the four synthetic transactions that the service's sample lookup already
  holds** (each tied to its customer). The sample data is not extended in this feature, so the
  variety of identifiers in accepted cases is limited by it; the cases vary in wording, amounts,
  currencies, reasons and language instead.
- **Language.** The dataset is mainly in Spanish: the 6 clean cases and, by default, every other
  category are written in Spanish; the 3 cases of the "Spanish and English" category are clean
  messages in English. The category keeps that name; the owner may rename it in the plan (for
  example, to a name that says "English") if it misleads.
- **"Unstable"** means a case is right in some of its graded runs and wrong in others. A case that
  is always wrong is not unstable, even if it is wrong in different ways: the report shows what the
  endpoint answered in each wrong call. The "right in every run" percentage is computed, for
  outcome and for fields separately, over the cases that were graded in every run; a case that lost
  a call to the provider is left out of that percentage and listed as incomplete, instead of being
  counted as right or wrong.
- **Latency** is the time of the whole in-process request as the caller sees it: the model call
  plus the service's own checks. It excludes any network between a client and a deployed server,
  which does not exist in this evaluation. With 90 calls the 95th percentile is approximate.
- **Cost** is an estimate: reported input and output tokens times the list prices in the table. It
  is not the provider's invoice and ignores discounts, caching and free quotas. The initial price
  entry for the model in use is read by the owner from the official pricing page on the day of
  the real run; it is never filled from memory.
- **The evaluation does not retry or pace its calls.** A provider failure is recorded and the run
  continues; retries and pacing are a later, deliberate decision (the service itself makes one
  model call per request and does not retry). The share of failed calls is measured over all the
  calls attempted. An invalid run (more than the threshold, 10% by default) is not documented as
  the real run and its figures are not published; for an invalid run the report still shows the
  number of failures and the figures that do not depend on grading (latency and cost over the
  calls that completed), marked as coming from an invalid run.
- **What counts as a provider failure.** Only four error kinds that the service already
  distinguishes (authentication, rate limit, timeout, provider unavailable) are failures kept out of
  the accuracy and counted toward the invalid-run threshold. A bad-request error and an answer with
  no text are graded as misses because a provider's content filter can produce them, and the
  prompt-injection cases are the most likely to be blocked: excluding them would hide exactly what
  the evaluation wants to measure, and 12 blocked calls of 90 would pass the 10% threshold by
  themselves. How a given provider surfaces a content block is not verified (the Azure adapter
  turns an answer with no text into the base error; whether a blocked prompt arrives as a
  bad-request error is to be seen in the real run).
- **The real run is paid and manual**: the owner runs it on their own account; the evaluation is
  never started by tests or CI. The results file of the documented run may be kept with the
  evidence; where it lives is decided in the plan.
- **Out of scope**: using a model as judge, comparing several models (a later feature), cases to
  test retrieval (RAG), optimizing the prompt or the checks, tracing and dashboards, and the manual
  evaluation workflow on GitHub (parked). Changes to the service's behavior are also out of scope:
  if the evaluation shows a weakness, fixing it is a separate feature.
- **Tests stay few**: 4 to 5, as set in FR-028, well under the point (about 15) at which
  principle I asks for a justification.
