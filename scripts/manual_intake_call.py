"""One real call to POST /disputes/intake with a real model, run by hand. NOT part of the tests
and never run in CI.

Usage, from the repository root (needs LLM_PROVIDER, anthropic or azure_openai, plus that
adapter's variables from .env.example, in the environment or in a local .env file):

    uv run python scripts/manual_intake_call.py

LLM_PROVIDER can also be set just for one run. In PowerShell:

    $env:LLM_PROVIDER = "azure_openai"; uv run python scripts/manual_intake_call.py

It sends one synthetic message through the real app, in process (FastAPI's TestClient, so no
server and no port), with the real model and the sample transactions. It prints the response of
the endpoint and, because the API never returns it, what the model actually wrote: its raw text,
token usage, the model that answered and the stop reason. It never prints a key. A real call
costs a small amount on your own account.
"""

import json
import os
import sys

from fastapi.testclient import TestClient

from disputes.llm import LLMClient, LLMConfigurationError, LLMRequest, LLMResponse
from disputes.llm.factory import build_llm_client
from disputes.llm.settings import load_provider_settings
from disputes.main import app
from disputes.routes import get_llm_client

# Synthetic. TX-1001 belongs to C-100 in the sample transactions.
MESSAGE = (
    "Hola, me cobraron dos veces la compra de la transacción TX-1001. Soy el cliente C-100. "
    "El valor fue de 45.000 pesos colombianos y el segundo cobro es un duplicado."
)


class RecordingClient:
    """Passes each call to the real client and keeps the last answer, so this script can show
    what the model wrote."""

    def __init__(self, inner: LLMClient) -> None:
        self.inner = inner
        self.last_answer: LLMResponse | None = None

    async def complete(self, request: LLMRequest) -> LLMResponse:
        self.last_answer = await self.inner.complete(request)
        return self.last_answer


def main() -> int:
    if os.environ.get("CI"):
        print("Refusing to run: the CI environment variable is set. This script is manual only.")
        return 2

    try:
        provider = load_provider_settings().llm_provider
        real_client = build_llm_client()
    except LLMConfigurationError as error:
        print(f"Configuration error: {error}")
        return 2

    recorder = RecordingClient(real_client)
    app.dependency_overrides[get_llm_client] = lambda: recorder
    print(f"Provider:    {provider}")
    print(f"Client:      {real_client!r}")
    print(f"Message:     {MESSAGE}")

    with TestClient(app) as client:
        response = client.post("/disputes/intake", json={"message": MESSAGE})

    print(f"HTTP status: {response.status_code}")
    print("Response body:")
    print(json.dumps(response.json(), indent=2, ensure_ascii=False))

    answer = recorder.last_answer
    if answer is None:
        print("The model gave no answer (the call failed; see the response above).")
    else:
        print(f"Model's raw answer: {answer.text}")
        print(f"Input tokens:  {answer.usage.input_tokens}")
        print(f"Output tokens: {answer.usage.output_tokens}")
        print(f"Model:       {answer.model}")
        print(f"Stop reason: {answer.stop_reason.value}")
    return 0 if response.status_code == 201 else 1


if __name__ == "__main__":
    sys.exit(main())
