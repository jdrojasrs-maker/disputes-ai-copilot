# Disputes AI Copilot

![CI](https://github.com/jdrojasrs-maker/disputes-ai-copilot/actions/workflows/ci.yml/badge.svg)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-Pydantic%20v2-009688)

**A FastAPI service for transaction disputes, with an AI copilot that turns a customer's free-text complaint into a validated dispute, built to treat the model's output as untrusted input.**

A customer says *"I was charged twice for TX-1001, I'm customer C-100, it was 45.000 COP"*. The service asks a language model what that message states, then **verifies every value against the text** before it creates anything. A model that invents a customer id, or obeys an instruction hidden in the message, never reaches the database.

> **Status: work in progress.** A personal portfolio project; all data is synthetic. Everything that exists is covered by automated tests and described under "What works today". Everything labeled **Planned** does not exist yet, and no quality, latency or cost figure appears here until it has been measured.

## Why this project

Disputes are a financial process, so the interesting problems are the ones where being wrong is expensive: a closed dispute must never reopen, two operators must not overwrite each other, and a language model must not be able to put made-up data into a financial record.

It is the AI half of a two-part system:

- **Bank** (a separate .NET, event-driven project) is the system being operated: transfers, a saga, idempotent handlers.
- **Disputes** (this repository) is the copilot that helps operate it: free-text intake, answers grounded in policy documents with citations, and an agent that can look up dispute and transfer state.

The two are independent. This service never modifies Bank.

## What works today

| Capability | Status |
|---|---|
| Create and fetch disputes, one error format for every error | Done |
| State machine with 5 allowed transitions, atomic under concurrent requests, with an audit history | Done |
| Provider-neutral `LLMClient` with Anthropic and Azure OpenAI adapters, and a test double | Done |
| `POST /disputes/intake`: free text to a validated dispute with a model, with every output checked | Done |
| Docker image (two stages, non-root) built and smoke-tested in CI | Done |
| Evaluation dataset and script, PostgreSQL, RAG with citations, agent, MCP server, public deployment | **Planned** (see the roadmap) |

## Architecture

```mermaid
flowchart LR
    client([Client])
    subgraph disputes["disputes-ai-copilot"]
        api["FastAPI routes<br/>one error format<br/>(Exists)"]
        domain["Models + state rules<br/>(Exists)"]
        repo["DisputeRepository (Protocol)<br/>Exists: in memory<br/>Planned: PostgreSQL"]
        intake["Intake: extract + checks<br/>(Exists)"]
        lookup["TransactionLookup (Protocol)<br/>Exists: synthetic sample<br/>Planned: Bank"]
        llm["LLMClient (Protocol)<br/>Exists: Anthropic, Azure OpenAI,<br/>test double"]
        rag["Retriever + pgvector<br/>(Planned)"]
        agent["LangGraph agent<br/>(Planned)"]
        mcp["MCP server, read-only<br/>(Planned)"]
    end
    bank[("Bank<br/>.NET, events<br/>read-only, synthetic")]
    providers(["Anthropic API<br/>Azure OpenAI"])

    client --> api
    api --> domain --> repo
    api --> intake --> llm --> providers
    api --> lookup
    api -.-> agent
    agent -.-> llm
    agent -.-> rag
    agent -.-> mcp
    lookup -.-> bank
    mcp -.-> bank
```

Solid lines exist today; dashed lines are planned. Each external dependency (the database, the model, Bank) sits behind a `Protocol`, so the replacement planned for each one (PostgreSQL, a real Bank read) does not touch the routes. The full design, with the reasoning behind each decision, is in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

### How intake treats the model's answer

```mermaid
flowchart TD
    A["POST /disputes/intake<br/>{message}"] --> B["One model call<br/>no retry, no repair"]
    B --> C{"Bare JSON, right shape,<br/>not cut off?"}
    C -- no --> X1["502 unreliable_model_answer"]
    C -- yes --> D{"Are the transaction id, customer id<br/>and amount written in the message?"}
    D -- no --> X1
    D -- yes --> E{"One transaction?"}
    E -- no --> X2["422 ambiguous_message"]
    E -- yes --> F{"Anything missing?"}
    F -- yes --> X3["422 missing_fields<br/>(lists which)"]
    F -- no --> G{"Valid as a dispute?"}
    G -- no --> X1
    G -- yes --> H{"Transaction exists<br/>for this customer?"}
    H -- no --> X4["422 transaction_not_found"]
    H -- yes --> I["201 dispute created, state open"]
```

The first failing check decides the error, and nothing is created on any error. The invented-value check comes before the missing-fields check on purpose: a model caught inventing a value cannot be trusted to say what is missing.

## Engineering decisions that matter

| Decision | Why |
|---|---|
| The model's answer is untrusted: strict JSON, no repair, each value checked against the message | A model can invent a value or follow an instruction hidden in the message. Repairing broken output would guess what the model meant |
| Transitions are an atomic compare-and-set ("change to X only if the state is still Y"); the loser gets `409`, not a retry | Two operators acting on one dispute must not silently overwrite a final state. In memory it is a lock; in PostgreSQL it becomes a conditional `UPDATE` |
| All allowed transitions live in one table; closed disputes never reopen | An invalid or reversible state corrupts the audit trail |
| `DisputeCreate` (input, rejects unknown fields) is separate from `Dispute` (record) | A client cannot inject system fields such as `state` |
| Errors carry fixed text and never repeat the customer's message, the model's answer, a key or the provider's own error | Nothing sensitive can leak through an error, a traceback or a log |
| The transaction lookup returns one boolean | "Does not exist" and "belongs to someone else" look identical, so ids cannot be enumerated |
| One model call per request and failures marked `retryable`; no hidden SDK retries | A silent retry multiplies cost and hides failures. Retrying will be a deliberate feature that reads the flag |
| Unit tests never reach a real model: a guard fails any test that opens a non-local connection | Fast, free, deterministic tests. One real call per provider was made by hand and documented |

## Try it

Requirements: Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run uvicorn disputes.main:app --reload
# interactive docs: http://127.0.0.1:8000/docs
```

Open a dispute and move it through its states (no model needed):

```bash
curl -s -X POST localhost:8000/disputes -H "Content-Type: application/json" -d '{
  "transaction_id": "TX-1001", "customer_id": "C-100", "amount": "45000.00",
  "currency": "COP", "reason": "duplicate_charge"}'

curl -s -X POST localhost:8000/disputes/<id>/transitions -H "Content-Type: application/json" \
  -d '{"to_state": "under_review", "note": "assigned to an analyst"}'
```

`POST /disputes/intake` needs a model: set `LLM_PROVIDER` and that provider's variables (see [LLM client configuration](#llm-client-configuration)), otherwise it answers `500 llm_not_configured`.

## Testing

Tests come first (red, then green) and are few and focused on business rules, concurrency and security. Everything runs with `uv run pytest`, and CI runs the tests, lints with `ruff`, builds the Docker image, checks that it does not run as root and that `GET /health` answers.

- **Intake**: the model is replaced by a scripted double, so the tests cover what the service does with *bad* answers: invented values, an obeyed injection, text that is not JSON, a cut-off answer, several transactions, every provider failure, and that nothing leaks into an error.
- **Shared behavior suite**: one suite runs the same checks against the test double and both real adapters (the SDKs run against an in-memory HTTP transport, with no network).
- **Concurrency**: see [Concurrency tests](#concurrency-tests) below, including what those tests do and do not prove.
- **Real model**: one real call per provider was made by hand and recorded in [`docs/evidence/`](docs/evidence/), including what each call does not show. They are not run in CI.

## Roadmap

Feature numbers are tentative. Each feature is specified with [Spec Kit](https://github.com/github/spec-kit) in `specs/` before it is built.

| # | Feature | Status |
|---|---|---|
| 001 | Create and fetch disputes | Done |
| 002 | State transitions, safe under concurrent requests | Done |
| 003 | LLM client abstraction: interface, fake for tests, Anthropic adapter | Done |
| — | Azure OpenAI adapter for the same interface (spec `004-azure-openai-adapter`) | Done |
| 004 | Intake: free text to a validated dispute (structured output; its Spec Kit directory is `005-disputes-intake`, since 004 went to the Azure adapter) | Done |
| 005 | Evaluation dataset and script (accuracy, latency, cost) | Planned |
| 006 | PostgreSQL persistence with migrations | Planned |
| 007 | RAG with cited sources over dispute policies (pgvector) | Planned |
| 008 | Public deployment (Azure Container Apps, scale to zero) | Planned |
| 009 | Agent (LangGraph) with `get_dispute` and `search_policy` tools | Planned |
| 010 | Read-only MCP server and deployment CI/CD | Planned |
| 011 | Response cache (Redis) and tracing (Langfuse) | Planned |
| 012 | Guardrails (PII, prompt injection) and a multi-model comparison | Planned |

Figures for quality, latency and cost will appear here only once they have been measured.

---

# Reference

## API

Five endpoints, covered by automated tests:

| Method and path | What it does | Responses |
|---|---|---|
| `POST /disputes` | Opens a dispute. It always starts in state `open`. | `201` with the dispute and a `Location` header; `422` on invalid input |
| `GET /disputes/{dispute_id}` | Fetches a dispute by id. | `200`; `404` if it does not exist; `422` if the id is not a UUID |
| `POST /disputes/intake` | Turns a free-text complaint into a validated dispute using a language model (see below). | `201` with the dispute and a `Location` header; `422`, `502`, `503`, `504` or `500` with a specific code; nothing is created on any error |
| `POST /disputes/{dispute_id}/transitions` | Moves a dispute to another state, with an optional `note`. Returns the updated dispute. | `200`; `404` if it does not exist; `409` if the move is not allowed or the state changed while the request was handled; `422` on an invalid body or id |
| `GET /health` | Liveness check. | `200` |

Input fields: `transaction_id`, `customer_id`, `amount` (greater than 0, up to 2 decimals and 12 digits), `currency` (3 uppercase letters), `reason` (`duplicate_charge`, `unrecognized_charge`, `product_not_received`, `incorrect_amount`, `refund_not_received`) and an optional `description` (up to 1000 characters). Unknown fields, such as `state`, are rejected.

A dispute has one of five states: `open`, `under_review`, `resolved`, `rejected`, `withdrawn`. Exactly five moves are allowed:

```text
open         -> under_review | withdrawn
under_review -> resolved | rejected | withdrawn
```

`resolved`, `rejected` and `withdrawn` are final: a closed dispute never reopens, and a move to the current state is refused. Any other move returns `409` with the code `invalid_transition` and leaves the dispute unchanged. The rules live in one table in `src/disputes/transitions.py`.

Every dispute response also carries `updated_at` (equal to `created_at` until the first change) and `history`, the list of successful state changes, oldest first. Each entry has `from_state`, `to_state`, `note` and `changed_at`. A refused request adds no entry.

Every error uses the same format, including unknown routes and wrong methods:

```json
{"error": {"code": "validation_error", "message": "Request validation failed",
           "details": [{"field": "amount", "message": "Input should be greater than 0"}]}}
```

### Dispute intake from free text

`POST /disputes/intake` takes `{"message": "..."}` (1 to 1000 characters, not blank, no other fields). One call to the model extracts a transaction id, customer id, amount, currency and reason; the service then checks that answer and, if every check passes, creates the dispute exactly as `POST /disputes` would. `description` is the original message, unchanged. The model's answer is treated as untrusted input and is never returned. The service makes one model call and does not retry.

The checks run in this order, and the first one that fails decides the error:

1. The answer must be bare JSON of the expected shape and not cut off (`unreliable_model_answer`, `502`). There is no repair of broken JSON.
2. The transaction id, the customer id and the amount the model gave must be written in the message (`unreliable_model_answer`). This is what stops a model that invents a value, or obeys an instruction hidden in the message.
3. The message must name one transaction (`ambiguous_message`, `422`).
4. Nothing required may be missing (`missing_fields`, `422`, one entry per absent field).
5. The values must pass the same validation as `POST /disputes` (otherwise `unreliable_model_answer`).
6. The transaction must exist and belong to that customer (`transaction_not_found`, `422`; one answer for "unknown" and "someone else's", on purpose).

Model provider failures have their own codes: `llm_authentication_error`, `llm_bad_request` and `llm_error` (`502`), `llm_rate_limited` and `llm_unavailable` (`503`), `llm_timeout` (`504`), and `llm_not_configured` (`500`). Only `503` and `504` are worth retrying. The full table is in [`specs/005-disputes-intake/contracts/intake-contract.md`](specs/005-disputes-intake/contracts/intake-contract.md).

Three examples (all synthetic), copied from running the app with the scripted test model. The message is `I was charged twice for transaction TX-1001. I am customer C-100. The amount was 45.000 COP and the second charge was a duplicate.`

A success (`201`):

```json
{"transaction_id": "TX-1001", "customer_id": "C-100", "amount": "45000", "currency": "COP",
 "reason": "duplicate_charge", "description": "I was charged twice for transaction TX-1001. ...",
 "id": "2769cd03-08d1-4055-b8ca-de15c75ff661", "state": "open",
 "created_at": "2026-11-28T14:22:48.132410Z", "updated_at": "2026-11-28T14:22:48.132410Z",
 "history": []}
```

The model did not state the customer or the amount (`422`):

```json
{"error": {"code": "missing_fields", "message": "The message does not state every required field",
           "details": [{"field": "customer_id", "message": "Not stated in the message"},
                       {"field": "amount", "message": "Not stated in the message"}]}}
```

The transaction does not exist for that customer (`422`):

```json
{"error": {"code": "transaction_not_found", "message": "Transaction not found for this customer",
           "details": []}}
```

**Evidence and limits:**
- One real call was made by hand with an Azure OpenAI deployment and recorded in [`docs/evidence/intake-real-call.md`](docs/evidence/intake-real-call.md): all five fields were right for that one message. The Anthropic adapter was not run with this endpoint. One message is not a measurement: **extraction accuracy, latency and cost are not measured** until the evaluation feature.
- Detecting several transactions depends on the model listing them; a message that names two but whose answer lists one is not caught as ambiguous.
- Amounts written in words or as `45 mil` are rejected, not interpreted.
- Intake is not idempotent: the same message twice creates two disputes.
- The transactions come from a small synthetic sample inside the service until Bank is read (feature 010). `POST /disputes` is unchanged and still accepts any transaction id.
- The endpoint needs `LLM_PROVIDER` and that provider's settings (see "LLM client configuration"); without them it answers `500` `llm_not_configured`.

### LLM client

A provider-neutral way to ask a language model, in `src/disputes/llm/`. It is a Python interface; the intake endpoint above is its only caller so far.

- **Interface**: `LLMClient.complete(request)`, async. A request has an optional system prompt, a non-empty list of messages (role `user` or `assistant`, text not empty) and `max_tokens`. There are no sampling parameters (`temperature`, `top_p`, `top_k`): they are rejected, because current Claude models reject them. The response is immutable: text, token usage, the model that answered and a neutral stop reason (`completed`, `max_tokens`, `other`). A cut-off answer is returned, not raised.
- **Failures**: provider errors become the service's own `LLMError` family (authentication, bad request, rate limit, timeout, provider unavailable, and a base error), each with a `retryable` flag. Nothing retries yet: **the adapter makes one attempt per call**, with the SDK's own automatic retries turned off.
- **Anthropic adapter**: `AnthropicLLMClient`, built from the environment. The API key is a secret value that is never printed, logged or put in an error message; a missing key fails with an error naming `ANTHROPIC_API_KEY` when the adapter is built, not when the module is imported.
- **Azure OpenAI adapter**: `AzureOpenAILLMClient`, built from `AZURE_OPENAI_BASE_URL`, `AZURE_OPENAI_API_KEY` and `AZURE_OPENAI_DEPLOYMENT`. It calls a chat model deployed in Microsoft Foundry (Azure OpenAI) and returns the same neutral response. It sends the maximum output tokens as `max_completion_tokens` (the service rejects `max_tokens`), names the deployment as the model, and maps `finish_reason` (`stop` to `completed`, `length` to `max_tokens`, anything else to `other`). Same rules as the Anthropic adapter: one attempt per call, the key is never printed or put in an error. Unlike the Anthropic adapter, an answer with no text (for example blocked by the content filter) or with no token usage raises the base `LLMError` instead of returning empty text; the two behave differently in that one case for now.
- **Fake for tests**: `FakeLLMClient` (in `tests/`) returns scripted answers and failures and records the requests. Unit tests never call a real model: a guard in `tests/conftest.py` makes any real network connection fail the test, and the adapter is tested with the real SDK against an in-memory HTTP transport.
- **Shared behavior tests**: one suite (`tests/test_llm_contract.py`) runs the same checks against the fake, the Anthropic adapter and the Azure OpenAI adapter, with no network.
- **Evidence of real calls**: one call per provider was made by hand and is recorded in [`docs/evidence/llm-client-anthropic.md`](docs/evidence/llm-client-anthropic.md) and [`docs/evidence/llm-client-azure-openai.md`](docs/evidence/llm-client-azure-openai.md), including what they do not show (latency, cost, most failure kinds). They are not run in CI.

## Current limits

- Disputes are stored **in memory**: they are lost on restart, and with several worker processes each process has its own copy.
- A transition is atomic (a lock inside the in-memory repository) only within one process. With several worker processes each has its own memory and its own lock; PostgreSQL (feature 006) is what removes that limit.
- No authentication. `POST /disputes` does not check that the transaction exists; `POST /disputes/intake` does, against synthetic sample data.
- The only AI behavior is the intake endpoint; its accuracy is not measured yet (see above).

## Run it

Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), and Docker (to build the image, and for PostgreSQL, used from feature 006 on).

```bash
uv sync
uv run uvicorn disputes.main:app --reload
# http://127.0.0.1:8000/docs
uv run pytest
```

### Docker image

```bash
docker build --tag disputes-ai-copilot .
docker run --rm --publish 8000:8000 disputes-ai-copilot
# http://127.0.0.1:8000/docs
```

The image is built in two stages (dependencies installed from `uv.lock` with `uv sync --locked`; the final stage holds only the virtual environment, with no uv, sources or dev tools), runs as a non-root user and has a health check on `GET /health`. It starts **one** uvicorn process on purpose: storage is in memory, so extra workers would each have their own data and their own lock.

CI builds the image on every push and pull request, checks that the container does not run as root and that `GET /health` answers. The image is not pushed to any registry yet (public deployment is feature 008).

### Concurrency tests

Transitions are tested for races at two levels, and the two prove different things:

- `test_transition_is_atomic_under_a_slow_read` (repository): 8 threads try the same move on one dispute while reads are made slow on purpose. Exactly one succeeds. Without the lock all 8 succeed, so this test is what proves the lock is needed.
- `tests/test_transition_concurrency.py` (HTTP): competing requests are released together by a barrier, 50 rounds per case, and every round must end with a valid state and an unbroken history. The barrier starts the requests together but cannot force the handlers to interleave, so these tests check that no round ends in an invalid result; they pass even without the lock.

### LLM client configuration

Needed by `POST /disputes/intake` and the manual calls. Copy `.env.example` to `.env` (ignored by git) and fill in:

| Variable | Required | Notes |
|---|---|---|
| `LLM_PROVIDER` | yes, for intake | `anthropic` or `azure_openai`: which adapter the endpoint builds. Read when the first request needs the model, not at import |
| `ANTHROPIC_API_KEY` | yes, for Anthropic | your own key; never commit it |
| `LLM_MODEL` | yes, for Anthropic | the model identifier to send; there is no default |
| `LLM_TIMEOUT_SECONDS` | no | default 60: the maximum wait for each phase of a call, not a total cap; shared by both adapters |
| `AZURE_OPENAI_BASE_URL` | yes, for Azure | the v1 endpoint of your resource, ending in `/openai/v1/` |
| `AZURE_OPENAI_API_KEY` | yes, for Azure | your own key; never commit it |
| `AZURE_OPENAI_DEPLOYMENT` | yes, for Azure | the deployment name, not the model id; `LLM_MODEL` is not used by this adapter |

```bash
uv run python scripts/manual_anthropic_call.py     # one real call, manual only; costs a small amount
uv run python scripts/manual_azure_openai_call.py  # the same for Azure OpenAI
uv run python scripts/manual_intake_call.py        # one real intake call, in process; needs LLM_PROVIDER
```

Local database (the service does not use it yet; it is ready for the persistence feature):

```bash
cp .env.example .env
docker compose up -d postgres
```

## Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md): components, design decisions, what exists and what is planned.
- [`specs/`](specs/): one folder per feature (spec, plan, tasks, API contract).
- [`docs/evidence/`](docs/evidence/): the manual real-model calls and their limits.
- [`.specify/memory/constitution.md`](.specify/memory/constitution.md): the project principles.

## Relationship to Bank

Independent. This service never modifies Bank. Later it will read transfer state through a documented, read-only interface using synthetic data.
