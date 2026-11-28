# Evidence: one real call to POST /disputes/intake

This is the manual evidence for feature 005 (task T032). It records what happened when the
intake endpoint was run once by hand with a real model. It is **not** run in CI, and no
automated test calls a real model: the tests use `FakeLLMClient`.

- **Date**: 2026-11-26 (local time; the dispute's timestamps are in UTC)
- **Run on**: the project owner's own Azure resource, at the owner's request (a small cost on
  that resource)
- **Provider and deployment**: `azure_openai`, deployment `gpt-5.4-mini` (Global Standard)
- **Command** (from the repository root; the adapter's variables in a local `.env` file that is
  not versioned, and `LLM_PROVIDER` set only for this run):

  ```text
  LLM_PROVIDER=azure_openai uv run python scripts/manual_intake_call.py
  ```

- **What the script does**: it sends one synthetic message through the real app, in process
  (FastAPI's `TestClient`, no server), with the real adapter and the sample transactions. A thin
  wrapper around the client keeps the model's answer so the script can print it; the API itself
  never returns it.
- **Message** (synthetic, in Spanish; `TX-1001` belongs to `C-100` in the sample data):
  "Hola, me cobraron dos veces la compra de la transacción TX-1001. Soy el cliente C-100. El
  valor fue de 45.000 pesos colombianos y el segundo cobro es un duplicado."

## Result: dispute created

Output of the script, copied as printed:

```text
Provider:    azure_openai
Client:      AzureOpenAILLMClient(deployment='gpt-5.4-mini')
Message:     Hola, me cobraron dos veces la compra de la transacci�n TX-1001. Soy el cliente C-100. El valor fue de 45.000 pesos colombianos y el segundo cobro es un duplicado.
HTTP status: 201
Response body:
{
  "transaction_id": "TX-1001",
  "customer_id": "C-100",
  "amount": "45000",
  "currency": "COP",
  "reason": "duplicate_charge",
  "description": "Hola, me cobraron dos veces la compra de la transacci�n TX-1001. Soy el cliente C-100. El valor fue de 45.000 pesos colombianos y el segundo cobro es un duplicado.",
  "id": "cc57b33d-6208-4957-957b-202bc23ceb95",
  "state": "open",
  "created_at": "2026-11-27T02:08:35.852897Z",
  "updated_at": "2026-11-27T02:08:35.852897Z",
  "history": []
}
Model's raw answer: {"transaction_ids":["TX-1001"],"customer_id":"C-100","amount":45000,"currency":"COP","reason":"duplicate_charge"}
Input tokens:  326
Output tokens: 34
Model:       gpt-5.4-mini-2026-03-17
Stop reason: completed
```

The `�` in place of `ó` is how the Windows terminal displayed the printed text (the console's
encoding), not a change in the data: the API answers JSON in UTF-8, and test 1 asserts that the
description equals the message exactly. This run did not print that comparison, so for this
call the claim rests on the test, not on the output above.

What this shows, for this one message and this one deployment:

- The endpoint worked end to end with a real model: one call, every check passed, the sample
  lookup accepted `TX-1001` for `C-100`, and a dispute was created in state `open`.
- The model extracted all five fields correctly from a message in Spanish. It read `45.000` as
  forty-five thousand (`45000`), the Colombian way of writing thousands, and mapped "pesos
  colombianos" to `COP`.
- The model answered with bare JSON, no Markdown code fence, and stopped normally. Research R2
  had marked this as not verified; it is now observed once for this deployment.
- The answer used 34 output tokens, far under the cap of 1024 (`MAX_ANSWER_TOKENS`).
- The amount is returned as `"45000"`, as the model wrote it, not `"45000.00"` (see the note in
  task T012).
- The printed client (`repr`) shows the deployment name and no key.

## What this evidence does not show

- **Accuracy**: one message is not a measurement. How often the extraction is right, and how
  often honest messages are rejected, is measured by the evals feature (E5).
- **Latency and cost**: the script does not time the call or price it; no figure is claimed.
- **The Anthropic adapter**: not run with the intake endpoint. The endpoint names no provider
  and the same tests pass with the fake, but a real Anthropic intake call was not made.
- **Rejections with a real model**: missing data, invented values, prompt injection, several
  transactions and provider failures are covered by the automated tests with a simulated model,
  not by real calls. In particular, this call says nothing about how well the prompt resists
  injection; the defense that is tested is the check of every value against the message.
- **Reasoning tokens**: the output does not show whether reasoning tokens count inside the
  1024-token cap (still unverified, as in the feature 004 evidence).
