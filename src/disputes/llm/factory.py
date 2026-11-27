"""Choose the model adapter from LLM_PROVIDER.

The adapters are imported inside the function, so importing this module (and with it the app)
loads no provider SDK and needs no key.
"""

from disputes.llm.client import LLMClient
from disputes.llm.settings import load_provider_settings


def build_llm_client() -> LLMClient:
    """Build the adapter that LLM_PROVIDER names, from the environment. Never called at import.

    A missing or unknown LLM_PROVIDER, or a missing setting of the chosen adapter, raises
    LLMConfigurationError naming the variable, never its value.
    """
    provider = load_provider_settings().llm_provider
    if provider == "anthropic":
        from disputes.llm.anthropic_adapter import AnthropicLLMClient

        return AnthropicLLMClient.from_env()
    # The setting accepts only the two names, so here it is "azure_openai".
    from disputes.llm.azure_openai_adapter import AzureOpenAILLMClient

    return AzureOpenAILLMClient.from_env()
