"""Chooses the LLM provider from configuration (`LLM_PROVIDER`)."""

from collections.abc import Callable

from app.core.config import Settings
from app.llm.ollama import OllamaProvider
from app.llm.provider import LLMProvider

# Add a provider here; callers and agents stay unchanged.
PROVIDERS: dict[str, Callable[[Settings], LLMProvider]] = {
    "ollama": OllamaProvider.from_settings,
}


def create_llm_provider(settings: Settings) -> LLMProvider:
    """Return the provider named by `settings.llm_provider`."""
    try:
        build = PROVIDERS[settings.llm_provider]
    except KeyError:
        known = ", ".join(sorted(PROVIDERS))
        raise ValueError(
            f"Unknown LLM_PROVIDER '{settings.llm_provider}'. Known providers: {known}."
        ) from None
    return build(settings)
